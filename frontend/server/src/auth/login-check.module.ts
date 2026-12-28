import { Global, Module } from '@nestjs/common';
import { RoleModule } from '../role/role.module';
import { SessionModule } from '../sessions/session.module';
import { UsersModule } from '../users/user.module';
import { LoginCheckService } from './login-check.service';
import { LoginTokens } from './login-tokens';

/** Global, because AuthGuard can protect a controller in any module. */
@Global()
@Module({
  imports: [UsersModule, SessionModule, RoleModule],
  providers: [LoginCheckService, { provide: LoginTokens, useFactory: () => new LoginTokens(process.env.LOGIN_PRIVATE_KEY) }],
  exports: [LoginCheckService, LoginTokens],
})
export class LoginCheckModule {}
