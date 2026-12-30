import { CanActivate, ExecutionContext, ForbiddenException, Injectable } from '@nestjs/common';
import { APP_GUARD, Reflector } from '@nestjs/core';
import { AuthGuard } from '../gaurds/auth/auth.guard';
import { Access, ACCESS_KEY } from './access.decorators';
import { isSuperAdmin } from './access.rules';

/** Runs after AuthGuard and checks whether the person may use this route. */
@Injectable()
export class AccessGuard implements CanActivate {
  constructor(private readonly reflector: Reflector) {}

  canActivate(context: ExecutionContext): boolean {
    const access = this.reflector.get<Access | undefined>(ACCESS_KEY, context.getHandler());
    const { user } = context.switchToHttp().getRequest();
    const allowed =
      access === 'everyone' ||
      (!!user &&
        (access === 'logged-in' ||
          (access === 'tenant_admin' && (isSuperAdmin(user) || user.permissions.includes('tenant_admin'))) ||
          (access === 'super_admin' && isSuperAdmin(user))));
    if (!allowed) throw new ForbiddenException('You may not do this.');
    return true;
  }
}

/** In front of the whole API, in this order. */
export const accessGuards = [
  { provide: APP_GUARD, useClass: AuthGuard },
  { provide: APP_GUARD, useClass: AccessGuard },
];
