// Creates a tenant, its "public" document category, the roles "admin" and "user", and one admin login.
// It writes to the database in .env, so only somebody with access to the server can use it. Usage, after "npm run build":
//   npm run --silent create-first-user -- "Tenant name" you@example.com First Last
// The password is generated and shown once.
import { existsSync } from 'node:fs';

const [tenantName, email, firstName, lastName] = process.argv.slice(2);
if (!lastName) {
  console.error('Usage: npm run --silent create-first-user -- "Tenant name" you@example.com First Last');
  process.exit(1);
}
const built = new URL('../dist/src/', import.meta.url);
if (!existsSync(new URL('setup/first-admin.js', built))) {
  console.error('Run "npm run build" first.');
  process.exit(1);
}

const { default: core } = await import('@nestjs/core');
const { default: main } = await import(new URL('app.module.js', built));
const { default: setup } = await import(new URL('setup/first-admin.js', built));

const app = await core.NestFactory.createApplicationContext(main.AppModule, { logger: ['error'] });
try {
  const { tenant_id, user_email, password } = await setup.createFirstAdmin(app, { tenantName, email, firstName, lastName });
  console.log(`Tenant:   ${tenant_id}`);
  console.log(`Login:    ${user_email}`);
  console.log(`Password: ${password}`);
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
} finally {
  await app.close();
}
