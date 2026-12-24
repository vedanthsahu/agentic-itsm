// Creates a tenant, its "public" document category, the roles "admin" and "user", and one admin login.
// The admin API must be running. Usage:
//   node scripts/create-first-user.mjs "Tenant name" you@example.com First Last
// The password is generated and shown once. Set ADMIN_API_URL if the API is not on this computer.
import { randomBytes } from 'node:crypto';

const [tenantName, email, firstName, lastName] = process.argv.slice(2);
if (!lastName) {
  console.error('Usage: node scripts/create-first-user.mjs "Tenant name" you@example.com First Last');
  process.exit(1);
}
const api = process.env.ADMIN_API_URL ?? 'http://localhost:3000/api';

async function call(method, path, body) {
  const response = await fetch(api + path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body && JSON.stringify(body),
  });
  const text = await response.text();
  if (!response.ok) throw new Error(`${method} ${path}: HTTP ${response.status} ${text}`);
  return text ? JSON.parse(text) : null;
}

// "public" lets a role search public documents. The others switch on parts of the web client.
const userPermissions = [
  'public', 'new_chat', 'knowledge_base', 'view_document', 'voice_assistant',
  'service_now_live', 'service_now_offline',
];
const adminPermissions = [...userPermissions, 'upload_document', 'tenant_admin', 'super_admin'];

const userPath = `/users/${encodeURIComponent(email)}`;
if (await call('GET', userPath)) {
  throw new Error(`${email} already exists. Nothing was changed.`);
}

const tenant = await call('POST', '/tenants', { tenant_name: tenantName });
const tenant_id = (tenant.data ?? tenant).tenant_id;
if (!tenant_id) throw new Error(`Unexpected answer: ${JSON.stringify(tenant)}`);

await call('POST', `/categories/${tenant_id}`, { permission: 'public', documentLabel: 'Public' });
await call('POST', '/role', { role_name: 'user', tenant_id, permissions: userPermissions });
await call('POST', '/role', { role_name: 'admin', tenant_id, permissions: adminPermissions });

const password = randomBytes(12).toString('base64url');
await call('POST', '/auth/register', {
  first_name: firstName,
  last_name: lastName,
  user_id: email,
  user_email: email,
  password,
  tenant_id,
});
await call('PATCH', userPath, { roles: ['admin'] });

const login = await call('POST', '/auth/login', { loginId: email, password });
console.log(`Tenant:   ${tenant_id}`);
console.log(`Login:    ${email}`);
console.log(`Password: ${password}`);
console.log(`Checked:  login works, ${login.user.permissions.length} permissions`);
