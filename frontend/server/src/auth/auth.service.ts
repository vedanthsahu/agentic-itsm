import {
  BadRequestException,
  ConflictException,
  Injectable,
  NotFoundException,
  UnauthorizedException,
} from '@nestjs/common';
import { randomInt } from 'crypto';
import * as bcrypt from 'bcryptjs';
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

@Injectable()
export class AuthService {
  private JWT_SECRET = process.env.JWT_SECRET || 'supersecret';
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

    const hashedPassword = await bcrypt.hash(dto.password, 10);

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

  async login(dto: LoginUserDto) {
    const user = await this.usersService.findOne({
      $or: [{ user_id: dto.loginId }, { user_email: dto.loginId }],
      is_deleted: false,
    });

    if (!user) {
      throw new NotFoundException('User not found');
    }

    const isMatch = await bcrypt.compare(dto.password, user.password_hash);
    if (!isMatch) throw new UnauthorizedException('Invalid credentials');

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
    user.access_token = token;
    await user.save();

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

  // Generate a 6-digit OTP
  private generateOtp(): string {
    return randomInt(100000, 1000000).toString();
  }

  async forgotPassword(dto: ForgotPasswordDto) {
    const user = await this.usersService.findOne({
      user_email: dto.user_email,
      is_deleted: false,
    });
    if (!user) throw new NotFoundException('User not found');

    const otp = this.generateOtp();
    const expiry = new Date(Date.now() + 10 * 60 * 1000); // 10 minutes

    user.reset_password_otp = otp;
    user.otp_expires_at = expiry;
    await user.save();

    if (process.env.SMTP_USER) {
      await this.mailService.sendResetOtp(user.user_email, otp);
    } else {
      // Only for local use: whoever can read this log can reset the password
      console.log(`No mail account is set up. OTP for ${dto.user_email}: ${otp}`);
    }

    return { message: 'OTP sent to registered email (valid for 10 minutes)' };
  }

  async resetPassword(dto: ResetPasswordDto) {
    const user = await this.usersService.findOne({
      user_email: dto.user_email,
      is_deleted: false,
    });
    if (!user) throw new NotFoundException('User not found');

    if (!user.reset_password_otp || !user.otp_expires_at) {
      throw new BadRequestException('No OTP requested');
    }

    if (user.otp_expires_at < new Date()) {
      throw new BadRequestException('OTP expired');
    }

    if (user.reset_password_otp != dto.otp) {
      throw new BadRequestException('Invalid OTP');
    }

    user.password_hash = await bcrypt.hash(dto.password, 10);
    user.reset_password_otp = undefined;
    user.otp_expires_at = undefined;

    await user.save();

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
    user.access_token = token;
    await user.save();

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
