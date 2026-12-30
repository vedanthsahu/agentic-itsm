import { RequestMethod } from '@nestjs/common';
import { APP_GUARD } from '@nestjs/core';
import { readdirSync } from 'fs';
import { join, resolve } from 'path';
import { AppModule } from '../../app.module';
import { ACCESS_KEY } from './access.decorators';
import { accessGuards } from './access.guard';

// Who may use each route of the admin API. A new route must be added here, and it stays closed until it says who may use it.
const EXPECTED = {
  'GET /': 'everyone',
  'GET /health': 'everyone',
  'GET /auth/sign-up': 'everyone',
  'POST /auth/register': 'everyone',
  'POST /auth/login': 'everyone',
  'POST /auth/refresh': 'everyone',
  'POST /auth/logout': 'everyone',
  'POST /auth/forgot-password': 'everyone',
  'POST /auth/reset-password': 'everyone',

  'GET /auth/me': 'logged-in',
  'GET /auth/profile': 'logged-in',
  'PATCH /auth/profile': 'logged-in',
  'GET /categories/:tenantId': 'logged-in',

  'GET /users': 'tenant_admin',
  'POST /users': 'tenant_admin',
  'GET /users/:user_email': 'tenant_admin',
  'PATCH /users/:user_email': 'tenant_admin',
  'DELETE /users/:user_email': 'tenant_admin',
  'GET /role': 'tenant_admin',
  'GET /role/all': 'tenant_admin',
  'POST /role': 'tenant_admin',
  'PATCH /role/:id': 'tenant_admin',
  'DELETE /role/:id': 'tenant_admin',
  'GET /permissions': 'tenant_admin',
  'POST /permissions': 'tenant_admin',
  'GET /permissions/:permission_id': 'tenant_admin',
  'PATCH /permissions/:permission_id': 'tenant_admin',
  'DELETE /permissions/:id': 'tenant_admin',
  'DELETE /permissions/:id/hard': 'tenant_admin',
  'POST /categories/:tenantId': 'tenant_admin',
  'PATCH /categories/:tenantId/:oldKey': 'tenant_admin',
  'DELETE /categories/:tenantId/:key': 'tenant_admin',
  'GET /tenants': 'tenant_admin',
  'GET /tenants/:tenantId': 'tenant_admin',

  'POST /tenants': 'super_admin',
  'PATCH /tenants/:tenantId': 'super_admin',
  'DELETE /tenants/:tenantId': 'super_admin',
  'DELETE /tenants/:tenantId/hard': 'super_admin',
  'GET /models': 'super_admin',
  'POST /models': 'super_admin',
  'GET /models/:modelKey': 'super_admin',
  'PATCH /models/:modelKey': 'super_admin',
  'DELETE /models/:modelKey': 'super_admin',
  'DELETE /models/:modelKey/hard': 'super_admin',
};

/** Reads the routes from the controllers themselves, so that a forgotten one shows up. */
async function routes() {
  const src = resolve(__dirname, '../..');
  const found: Record<string, string | undefined> = {};
  for (const file of readdirSync(src, { recursive: true }) as string[]) {
    if (!file.endsWith('.controller.ts')) continue;
    for (const controller of Object.values(await import(join(src, file))) as any[]) {
      const base = Reflect.getMetadata('path', controller);
      for (const name of Object.getOwnPropertyNames(controller.prototype)) {
        const handler = controller.prototype[name];
        const method = Reflect.getMetadata('method', handler);
        if (method === undefined) continue;
        const path = `/${base}/${Reflect.getMetadata('path', handler)}`.replace(/\/+/g, '/').replace(/(.)\/$/, '$1');
        found[`${RequestMethod[method]} ${path}`] = Reflect.getMetadata(ACCESS_KEY, handler);
      }
    }
  }
  return found;
}

describe('access to the admin API', () => {
  it('is decided for every route', async () => expect(await routes()).toEqual(EXPECTED), 60_000);

  it('is checked in front of the whole API, first the login and then the permission', () => {
    const guards = Reflect.getMetadata('providers', AppModule).filter((provider: any) => provider.provide === APP_GUARD);
    expect(guards).toEqual(accessGuards);
    expect(guards.map((guard: any) => guard.useClass.name)).toEqual(['AuthGuard', 'AccessGuard']);
  });
});
