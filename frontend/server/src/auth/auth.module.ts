import { Module } from '@nestjs/common';
import { AuthService } from './auth.service';
import { AuthController } from './auth.controller';
import { UsersModule } from '../users/user.module';
import { TenantModule } from 'src/tenants/tenant.module';
import { SessionModule } from 'src/sessions/session.module';
import { RoleModule } from 'src/role/role.module';

@Module({
  imports: [UsersModule, TenantModule, SessionModule, RoleModule],
  providers: [AuthService],
  controllers: [AuthController],
})
export class AuthModule {}
