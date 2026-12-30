import { INestApplicationContext } from '@nestjs/common';
import { randomBytes } from 'crypto';
import { CategoriesService } from '../categories/categories.service';
import { hashPassword } from '../common/passwords/passwords';
import { PermissionsService } from '../permissions/permissions.service';
import { RoleService } from '../role/role.service';
import { TenantService } from '../tenants/tenant.service';
import { UsersService } from '../users/user.service';

// "public" lets a role search public documents. The others switch on parts of the web client.
const USER_PERMISSIONS = {
  public: 'Public documents',
  new_chat: 'New chat',
  knowledge_base: 'Knowledge base',
  view_document: 'View documents',
  voice_assistant: 'Voice assistant',
  service_now_live: 'ServiceNow, live',
  service_now_offline: 'ServiceNow, stored incidents',
};
const ADMIN_PERMISSIONS = { ...USER_PERMISSIONS, upload_document: 'Upload documents', tenant_admin: 'Manage the tenant' };

interface FirstAdmin {
  tenantName: string;
  email: string;
  firstName: string;
  lastName: string;
}

/** Creates a tenant with its "public" category, the roles "user" and "admin", and one person who is a super admin. */
export async function createFirstAdmin(app: INestApplicationContext, { tenantName, email, firstName, lastName }: FirstAdmin) {
  const users = app.get(UsersService, { strict: false });
  const roles = app.get(RoleService, { strict: false });
  const permissions = app.get(PermissionsService, { strict: false });
  const user_email = email.trim().toLowerCase(); // as the login page sends it
  if (await users.findOne({ user_email })) throw new Error(`${user_email} already exists. Nothing was changed.`);

  const { tenant_id } = await app.get(TenantService, { strict: false }).create({ tenant_name: tenantName, users: [user_email] });
  await app.get(CategoriesService, { strict: false }).addCategory(tenant_id, 'public', 'Public');
  for (const [permission_id, permission_name] of Object.entries(ADMIN_PERMISSIONS)) {
    await permissions.createPermission({ permission_id, permission_name, tenant_id, type: 'ui' });
  }
  const user = await roles.create({ role_name: 'user', tenant_id, permissions: Object.keys(USER_PERMISSIONS) });
  const admin = await roles.create({ role_name: 'admin', tenant_id, permissions: [...Object.keys(ADMIN_PERMISSIONS), 'super_admin'] });

  const password = randomBytes(12).toString('base64url');
  await users.createUser({
    first_name: firstName,
    last_name: lastName,
    user_id: user_email,
    user_email,
    password_hash: await hashPassword(password),
    tenant_id,
    roles: [admin.role_id],
    preferences: { theme: 'dark', language: 'en', notifications: true },
  });
  return { tenant_id, user_email, password, roles: [user.role_id, admin.role_id] };
}
