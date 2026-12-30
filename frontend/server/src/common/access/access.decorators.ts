import { createParamDecorator, ExecutionContext, SetMetadata } from '@nestjs/common';

export const ACCESS_KEY = 'access';
export type Access = 'everyone' | 'logged-in' | 'tenant_admin' | 'super_admin';

// Every route needs one of these. Without one it is closed.
export const Public = () => SetMetadata(ACCESS_KEY, 'everyone' satisfies Access);
export const LoggedIn = () => SetMetadata(ACCESS_KEY, 'logged-in' satisfies Access);
/** Admins of a tenant, and super admins. Which tenant they may work on is decided by tenantFor(). */
export const TenantAdmin = () => SetMetadata(ACCESS_KEY, 'tenant_admin' satisfies Access);
export const SuperAdmin = () => SetMetadata(ACCESS_KEY, 'super_admin' satisfies Access);

/** The person who sent the request, as AuthGuard found them. */
export const CurrentUser = createParamDecorator((_data: unknown, context: ExecutionContext) => context.switchToHttp().getRequest().user);
