import {
  BadRequestException,
  ConflictException,
  ForbiddenException,
  Injectable,
  Logger,
  UnauthorizedException,
} from '@nestjs/common';
import { createHmac, randomInt, timingSafeEqual } from 'crypto';
import { UsersService } from '../users/user.service';
import { RegisterUserDto } from '../users/dto/register-user.dto';
import { LoginUserDto } from '../users/dto/login-user.dto';
import { ForgotPasswordDto } from '../users/dto/forgot-password.dto';
import { ResetPasswordDto } from '../users/dto/reset-password.dto';
import { UpdateProfileDto } from '../users/dto/update-profile.dto';
import { RoleService } from 'src/role/role.service';
import { TenantService } from 'src/tenants/tenant.service';
import { Session } from 'src/sessions/schemas/session.schema';
import { SessionService } from 'src/sessions/session.service';
import { MailService } from 'src/common/services/mail.service';
import { checkPassword, hashPassword } from 'src/common/passwords/passwords';
import { LoggedInUser, LoginCheckService } from './login-check.service';
import { NewLogin } from './login-cookies';
import { LoginLimitsService } from './login-limits.service';
import { LoginTokens } from './login-tokens';

const TRIES_PER_ACCOUNT = 5;
const TRIES_PER_ADDRESS = 50;
const CODE_MINUTES = 10;

@Injectable()
export class AuthService {
  private readonly logger = new Logger(AuthService.name);
  private JWT_SECRET = process.env.JWT_SECRET;

  constructor(
    private readonly usersService: UsersService,
    private readonly tenantService: TenantService,
    private readonly sessions: SessionService,
    private readonly loginCheck: LoginCheckService,
    private readonly tokens: LoginTokens,
    private readonly mailService: MailService,
    private readonly limits: LoginLimitsService,
    private readonly roles: RoleService,
  ) {}

  /** Tenant names are only shown when people have to choose one. */
  async signUpOptions() {
    const open = signUpIsOpen();
    const tenants = open ? await this.tenantService.findAll() : [];
    return { open, tenants: tenants.map(({ tenant_id, tenant_name }) => ({ tenant_id, tenant_name })) };
  }

  /** What the profile page shows about a person besides the login. */
  async profile(user: LoggedInUser) {
    const [tenant, roles] = await Promise.all([
      this.tenantService.findByTenantId(user.tenant_id),
      this.roles.findAll(user.tenant_id),
    ]);
    return {
      tenant_name: tenant.tenant_name,
      roles: roles.filter((role) => user.roles.includes(role.role_id)).map((role) => role.role_name),
    };
  }

  async changeProfile(user: LoggedInUser, changes: UpdateProfileDto) {
    const { first_name, last_name } = await this.usersService.updateUserByEmail(user.user_email, changes);
    return { first_name, last_name };
  }

  async registerUser(dto: RegisterUserDto) {
    if (!signUpIsOpen()) throw new ForbiddenException('Please ask an admin for an account.');
    await this.tenantService.findByTenantId(dto.tenant_id);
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

    const { session, token } = await this.sessions.start(user);
    return this.newLogin(session, await this.loginCheck.describe(user, session), token);
  }

  /** Continues a session. Nobody comes back when the token is not valid or the person may no longer log in. */
  async renew(refreshToken?: string) {
    const renewed = refreshToken && (await this.sessions.renew(refreshToken));
    const user = renewed && (await this.loginCheck.userOf(renewed.session));
    return user ? this.newLogin(renewed.session, user, renewed.token) : null;
  }

  async logout({ access, refresh }: { access?: string; refresh?: string }) {
    if (refresh) await this.sessions.endByToken(refresh);
    const claims = this.tokens.read(access);
    if (claims) await this.sessions.end(claims.sessionId);
  }

  private newLogin(session: Session, user: LoggedInUser, refreshToken?: string): NewLogin & { user: LoggedInUser } {
    const accessToken = this.tokens.create(String(session.user_id), String(session._id));
    return { accessToken, refreshToken, expiresAt: session.expires_at, user };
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
}

/** Read each time, because the settings are loaded after this file. */
function signUpIsOpen() {
  return process.env.ALLOW_SIGN_UP === 'true';
}

function loginKey(login: string) {
  return `login-account:${login.toLowerCase()}`;
}
