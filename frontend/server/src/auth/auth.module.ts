import { Module } from '@nestjs/common';
import { MongooseModule } from '@nestjs/mongoose';
import { AuthService } from './auth.service';
import { AuthController } from './auth.controller';
import { UsersModule } from '../users/user.module';
import { TenantModule } from 'src/tenants/tenant.module';
import { SessionModule } from 'src/sessions/session.module';
import { RoleModule } from 'src/role/role.module';
import { MailService } from 'src/common/services/mail.service';
import { LoginLimitsService } from './login-limits.service';
import { LoginAttempt, LoginAttemptSchema } from './schemas/login-attempt.schema';

@Module({
  imports: [
    MongooseModule.forFeature([{ name: LoginAttempt.name, schema: LoginAttemptSchema }]),
    UsersModule, TenantModule, SessionModule, RoleModule,
  ],
  providers: [AuthService, MailService, LoginLimitsService],
  controllers: [AuthController],
})
export class AuthModule {}
