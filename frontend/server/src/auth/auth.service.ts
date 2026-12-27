import {
  BadRequestException,
  ConflictException,
  Injectable,
  Logger,
  UnauthorizedException,
} from '@nestjs/common';
import { createHmac, randomInt, timingSafeEqual } from 'crypto';
import * as jwt from 'jsonwebtoken';
import { UsersService } from '../users/user.service';
import { RegisterUserDto } from '../users/dto/register-user.dto';
import { LoginUserDto } from '../users/dto/login-user.dto';
import { ForgotPasswordDto } from '../users/dto/forgot-password.dto';
import { ResetPasswordDto } from '../users/dto/reset-password.dto';
import { TenantService } from 'src/tenants/tenant.service';
import { SessionService } from 'src/sessions/session.service';
import { RoleService } from 'src/role/role.service';
import { Role } from 'src/role/schemas/role.schema';
import { SsoLoginDto } from '../users/dto/sso-login.dto';
import { ConfigService } from '@nestjs/config';
import { MailService } from 'src/common/services/mail.service';
import { checkPassword, hashPassword } from 'src/common/passwords/passwords';
import { LoginLimitsService } from './login-limits.service';

const TRIES_PER_ACCOUNT = 5;
const TRIES_PER_ADDRESS = 50;
const CODE_MINUTES = 10;

@Injectable()
export class AuthService {
  private readonly logger = new Logger(AuthService.name);
  private JWT_SECRET = process.env.JWT_SECRET;
  private EXPIRES_IN = process.env.EXPIRES_IN || '1h';
  private ssoServerUrl = this.configService.get<string>("SSO_SERVER_URL")
  private ssoRedirectUrl= this.configService.get<string>("SSO_REDIRECT_URL")

  constructor(
    private readonly usersService: UsersService,
    private readonly tenantService: TenantService,
    private readonly sessionService: SessionService,
    private readonly rolesService: RoleService,
    private readonly configService: ConfigService,
    private readonly mailService: MailService,
    private readonly limits: LoginLimitsService,
  ) {}

  async registerUser(dto: RegisterUserDto) {
    const existing = await this.usersService.findOne({
      user_email: dto.user_email,
      is_deleted: false,
    });
    if (existing) throw new ConflictException('Email already registered');

    const userIdExisting = await this.usersService.findOne({
      user_id: dto.user_id,
      is_deleted: false,
    });
    if (userIdExisting)
      throw new ConflictException('User Id already registered');

    const hashedPassword = await hashPassword(dto.password);

    const user = await this.usersService.createUser({
      first_name: dto.first_name,
      last_name: dto.last_name,
      user_email: dto.user_email,
      user_id: dto.user_id,
      password_hash: hashedPassword,
      tenant_id: dto.tenant_id,
      preferences: { theme: 'dark', language: 'en', notifications: true },
      roles: ['user'],
      is_active: true,
      is_deleted: false,
    });
    await this.tenantService.addTenantUser(dto.tenant_id, user.user_email);

    return {
      message: 'User registered successfully',
      user_email: user.user_email,
    };
  }

  async login(dto: LoginUserDto, address: string) {
    const addressKey = `login-address:${address}`;
    await this.limits.take(addressKey, TRIES_PER_ADDRESS);
    const user = await this.usersService.findActive({
      $or: [{ user_id: dto.loginId }, { user_email: dto.loginId }],
    });
    // Counted before the check, so that many requests at once cannot get extra tries
    const accountKey = loginKey(user?.user_email ?? dto.loginId);
    await this.limits.take(accountKey, TRIES_PER_ACCOUNT);

    const { ok, outdated } = await checkPassword(dto.password, user?.password_hash);
    if (!ok) throw new UnauthorizedException('Wrong login or password');

    await Promise.all([this.limits.clear(accountKey), this.limits.giveBack(addressKey)]);
    if (outdated) {
      await this.usersService.replacePassword(user._id, user.password_hash, await hashPassword(dto.password));
    }

    const session = await this.sessionService.create({
      user_email: user.user_email,
      tenant_id: user.tenant_id,
    });

    const permissions = await this.getMergedPermissions(
      user.roles,
      user.tenant_id,
    );
    const token = jwt.sign(
      {
        sub: user._id,
        // user_id:user?.user_id,
        user_email: user.user_email,
        tenant_id: user.tenant_id,
        session_id: session._id,
        roles: user.roles,
        permissions,
      },
      this.JWT_SECRET,
      {
        expiresIn: this.EXPIRES_IN,
      },
    );

    return {
      message: 'Login successful',
      access_token: token,
      user: {
        user_email: user.user_email,
        first_name: user.first_name,
        last_name: user.last_name,
        roles: user.roles,
        permissions,
        user_id: user.user_id,
        tenant_id: user.tenant_id,
        session_id: session._id,
        preferences: user.preferences,
      },
    };
  }

  async forgotPassword(dto: ForgotPasswordDto, address: string) {
    await this.limits.take(`reset-address:${address}`, TRIES_PER_ADDRESS);
    await this.limits.take(`reset-account:${dto.user_email.toLowerCase()}`, TRIES_PER_ACCOUNT);

    // Not awaited: neither the answer nor the time it takes may show whether the account exists
    this.sendResetCode(dto.user_email).catch((error) =>
      this.logger.error(`Could not send a password reset code: ${error.message}`, error.stack),
    );
    return { message: `If this account exists, a code is on its way. It is valid for ${CODE_MINUTES} minutes.` };
  }

  private async sendResetCode(user_email: string) {
    const user = await this.usersService.findActive({ user_email });
    if (!user) return;

    const code = randomInt(10_000_000, 100_000_000).toString();
    const expires = new Date(Date.now() + CODE_MINUTES * 60 * 1000);
    await this.usersService.setResetCode(user._id, this.hashCode(user._id, code), expires);

    if (process.env.SMTP_USER) {
      await this.mailService.sendResetOtp(user.user_email, code);
    } else {
      // Only for local use: whoever can read this log can reset the password
      console.log(`No mail account is set up. OTP for ${user.user_email}: ${code}`);
    }
  }

  /** Keyed, because a plain hash of 8 digits can be reversed by trying them all. */
  private hashCode(userId: unknown, code: string) {
    return createHmac('sha256', this.JWT_SECRET).update(`password-reset:${userId}:${code}`).digest('hex');
  }

  async resetPassword(dto: ResetPasswordDto, address: string) {
    await this.limits.take(`reset-address:${address}`, TRIES_PER_ADDRESS);
    const user = await this.usersService.useResetTry(dto.user_email, TRIES_PER_ACCOUNT);
    const done =
      user &&
      timingSafeEqual(Buffer.from(user.reset_code_hash), Buffer.from(this.hashCode(user._id, dto.otp))) &&
      (await this.usersService.finishReset(user._id, user.reset_code_hash, await hashPassword(dto.password)));
    if (!done) throw new BadRequestException('The code is wrong or no longer valid. You can request a new one.');

    await this.limits.clear(loginKey(user.user_email));
    return { message: 'Password reset successful' };
  }

  async getMergedPermissions(
    roleIds: string[],
    tenantId: string,
  ): Promise<string[]> {
    // Fetch roles in parallel and handle failures individually
    const rolePromises = roleIds.map((id) =>
      this.rolesService.findOneByIdAndTenant(id, tenantId),
    );
    
    const results = await Promise.allSettled(rolePromises);

    // Filter out rejected promises
    const rolesData = results
      .filter((r) => r.status === 'fulfilled')
      .map((r: PromiseFulfilledResult<Role>) => r.value);

    // Merge permissions from all successfully fetched roles
    const mergedPermissions = [
      ...new Set(rolesData.flatMap((role) => role.permissions || [])),
    ];

    return mergedPermissions;
  }

  ssoLogin() {
    return { ssoRedirectUrl : `${this.ssoServerUrl}?redirectUI=${this.ssoRedirectUrl}`}
  }

  async ssoSuccess(dto: SsoLoginDto) {
    const ssoToken  = dto.token
    const ssoUser = await jwt.decode(ssoToken)

    let user = await this.usersService.findOne({
      user_email: ssoUser.mail,
      is_deleted: false,
    });
    
    if(!user) {
        const tenant_id = 'default'
        user = await this.usersService.createUser({
        first_name: ssoUser.givenName,
        last_name: ssoUser.surname,
        user_email: ssoUser.mail,
        user_id: ssoUser.mail,
        tenant_id,
        preferences: { theme: 'dark', language: 'en', notifications: true },
        roles: ['user'],
        is_active: true,
        is_deleted: false,
      });
      await this.tenantService.addTenantUser(user.tenant_id, user.user_email);
    }

    const session = await this.sessionService.create({
      user_email: user.user_email,
      tenant_id: user.tenant_id,
    });

    const permissions = await this.getMergedPermissions(
      user.roles,
      user.tenant_id,
    );
    const token = jwt.sign(
      {
        sub: user._id,
        user_email: user.user_email,
        tenant_id: user.tenant_id,
        session_id: session._id,
        roles: user.roles,
        permissions,
      },
      this.JWT_SECRET,
      {
        expiresIn: this.EXPIRES_IN,
      },
    );

    return {
      message: 'Login successful',
      access_token: token,
      user: {
        user_email: user.user_email,
        first_name: user.first_name,
        last_name: user.last_name,
        roles: user.roles,
        permissions,
        user_id: user.user_id,
        tenant_id: user.tenant_id,
        session_id: session._id,
        preferences: user.preferences,
      },
    };
  }
}

function loginKey(login: string) {
  return `login-account:${login.toLowerCase()}`;
}
