import { CanActivate, ExecutionContext, Injectable, UnauthorizedException } from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import { LoginCheckService } from 'src/auth/login-check.service';
import { readLoginCookies } from 'src/auth/login-cookies';
import { ACCESS_KEY } from 'src/common/access/access.decorators';

/** Lets only logged-in people through and puts them into request.user, with their current roles. */
@Injectable()
export class AuthGuard implements CanActivate {
  constructor(
    private readonly reflector: Reflector,
    private readonly loginCheck: LoginCheckService,
  ) {}

  async canActivate(context: ExecutionContext): Promise<boolean> {
    if (this.reflector.get(ACCESS_KEY, context.getHandler()) === 'everyone') return true;

    const request = context.switchToHttp().getRequest();
    request.user = await this.loginCheck.check(readLoginCookies(request).access);
    if (!request.user) throw new UnauthorizedException('Please log in.');
    return true;
  }
}
