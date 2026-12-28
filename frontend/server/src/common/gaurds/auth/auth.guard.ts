import { CanActivate, ExecutionContext, Injectable, UnauthorizedException } from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import { LoginCheckService } from 'src/auth/login-check.service';
import { readLoginCookies } from 'src/auth/login-cookies';
import { IS_PUBLIC_KEY } from 'src/common/decorators/public.decorator';

/** Lets only logged-in people through and puts them into request.user, with their current roles. */
@Injectable()
export class AuthGuard implements CanActivate {
  constructor(
    private readonly reflector: Reflector,
    private readonly loginCheck: LoginCheckService,
  ) {}

  async canActivate(context: ExecutionContext): Promise<boolean> {
    const isPublic = this.reflector.getAllAndOverride<boolean>(IS_PUBLIC_KEY, [context.getHandler(), context.getClass()]);
    if (isPublic) return true;

    const request = context.switchToHttp().getRequest();
    request.user = await this.loginCheck.check(readLoginCookies(request).access);
    if (!request.user) throw new UnauthorizedException('Please log in.');
    return true;
  }
}
