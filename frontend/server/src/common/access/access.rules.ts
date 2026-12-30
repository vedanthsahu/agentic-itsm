import { ForbiddenException, NotFoundException } from '@nestjs/common';
import type { LoggedInUser } from '../../auth/login-check.service';

type Person = Pick<LoggedInUser, 'tenant_id' | 'permissions'>;

const SUPER_ADMIN = 'super_admin';

export function isSuperAdmin(person: Person) {
  return person.permissions.includes(SUPER_ADMIN);
}

/**
 * The tenant to work on: the person's own, or any tenant for a super admin. For everybody else, other tenants do not
 * exist, so the answer does not show whether the name was right.
 */
export function tenantFor(person: Person, asked?: string): string {
  if (!asked || asked === person.tenant_id) return person.tenant_id;
  if (isSuperAdmin(person)) return asked;
  throw new NotFoundException('Not found');
}

/** Only a super admin may give, change or take away the rights of a super admin. */
export function checkMayHandle(person: Person, permissions: string[] = []) {
  if (permissions.includes(SUPER_ADMIN) && !isSuperAdmin(person)) {
    throw new ForbiddenException('Only a super admin may do this.');
  }
}
