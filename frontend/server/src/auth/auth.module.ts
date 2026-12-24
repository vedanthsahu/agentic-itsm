import { Module } from '@nestjs/common';
import { AuthService } from './auth.service';
import { AuthController } from './auth.controller';
import { UsersModule } from '../users/user.module';
import { TenantModule } from 'src/tenants/tenant.module';
import { SessionModule } from 'src/sessions/session.module';
import { RoleModule } from 'src/role/role.module';
import { MailService } from 'src/common/services/mail.service';

@Module({
  imports: [UsersModule, TenantModule, SessionModule, RoleModule],
  providers: [AuthService, MailService],
  controllers: [AuthController],
})
export class AuthModule {}
