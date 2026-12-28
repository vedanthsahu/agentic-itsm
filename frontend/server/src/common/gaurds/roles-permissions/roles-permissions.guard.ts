import {
  Injectable,
  CanActivate,
  ExecutionContext,
  ForbiddenException,
} from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import { ROLES_KEY } from '../../decorators/roles.decorator';
import { PERMISSIONS_KEY } from '../../decorators/permissions.decorator';

@Injectable()
export class RolesPermissionsGuard implements CanActivate {
  constructor(private reflector: Reflector) {}

  canActivate(context: ExecutionContext): boolean {
    const requiredRoles = this.reflector.getAllAndOverride<string[]>(ROLES_KEY, [
      context.getHandler(),
      context.getClass(),
    ]);

    const requiredPermissions = this.reflector.getAllAndOverride<string[]>(
      PERMISSIONS_KEY,
      [context.getHandler(), context.getClass()],
    );

    const request = context.switchToHttp().getRequest();
    const user = request.user; // set by AuthGuard

    if (!user) throw new ForbiddenException('User not authenticated');

    const userRoles = user.roles || [];
    const userPermissions = user.permissions || [];

    if (userRoles.length === 0) {
      throw new ForbiddenException('User has no assigned roles');
    }

    // Check roles
    if (requiredRoles && !requiredRoles.some((r) => userRoles.includes(r))) {
      throw new ForbiddenException(`Access denied: your account role does not permit this action. Required roles: ${requiredRoles.join(', ')}`);
    }

    // Check permissions
    if (
      requiredPermissions &&
      !requiredPermissions.every((p) => userPermissions.includes(p))
    ) {
      throw new ForbiddenException('Access denied: your account does not have the required permissions.');
    }

    return true;
  }
}
