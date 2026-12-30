import { INestApplication, Logger } from '@nestjs/common';
import { getModelToken } from '@nestjs/mongoose';
import { Test } from '@nestjs/testing';
import { model } from 'mongoose';
import * as request from 'supertest';
import { configureApp, configureProxy } from './app.setup';
import { AuthController } from './auth/auth.controller';
import { AuthService } from './auth/auth.service';
import { LoginCheckService } from './auth/login-check.service';
import { accessGuards } from './common/access/access.guard';
import { CategoriesController } from './categories/categories.controller';
import { CategoriesService } from './categories/categories.service';
import { PermissionsController } from './permissions/permissions.controller';
import { PermissionsService } from './permissions/permissions.service';
import { RoleController } from './role/role.controller';
import { RoleService } from './role/role.service';
import { TenantController } from './tenants/tenant.controller';
import { TenantService } from './tenants/tenant.service';
import { User, UserSchema } from './users/schemas/user.schema';
import { UserAdminService } from './users/user-admin.service';
import { UsersController } from './users/user.controller';
import { UsersService } from './users/user.service';

// Real documents, so that the answers are built as in production. Only the database calls are replaced.
const UserModel = model<User>('SetupSpecUser', UserSchema);
const stored = () =>
  UserModel.hydrate({
    _id: '64b000000000000000000001',
    user_id: 'ann',
    user_email: 'ann@example.com',
    first_name: 'Ann',
    last_name: 'Lee',
    tenant_id: 't1',
    roles: ['user'],
    password_hash: 'HASH',
    access_token: 'TOKEN',
    reset_password_otp: '123456',
    otp_expires_at: new Date(),
    reset_code_hash: 'CODE',
    reset_code_tries: 1,
  } as any);

const newLogin = () => ({
  accessToken: 'ACCESS',
  refreshToken: 'REFRESH',
  expiresAt: new Date(Date.now() + 60_000),
  user: { user_email: 'ann@example.com' },
});

const admin = { user_email: 'boss@example.com', tenant_id: 't1', roles: ['admin'], permissions: ['tenant_admin', 'super_admin'] };

describe('the API as a whole', () => {
  let app: INestApplication;
  let http: ReturnType<typeof request>;
  const auth = { login: jest.fn(), registerUser: jest.fn(), resetPassword: jest.fn(), renew: jest.fn(), logout: jest.fn() };
  const roles = { create: jest.fn(), update: jest.fn(), findOneByIdAndTenant: jest.fn(), permissionsOf: jest.fn(), checkMayGive: jest.fn() };
  const permissions = { createPermission: jest.fn(), updatePermissionById: jest.fn() };
  const categories = { addCategory: jest.fn(), editCategory: jest.fn() };
  const tenants = { create: jest.fn(), updateTenant: jest.fn() };
  const update = jest.spyOn(UserModel, 'findOneAndUpdate');
  let errorLog: jest.SpyInstance;

  beforeAll(async () => {
    const module = await Test.createTestingModule({
      controllers: [
        AuthController, UsersController, RoleController, PermissionsController, CategoriesController, TenantController,
      ],
      providers: [
        ...accessGuards,
        UsersService,
        UserAdminService,
        { provide: getModelToken(User.name), useValue: UserModel },
        { provide: AuthService, useValue: auth },
        { provide: LoginCheckService, useValue: { check: async () => admin } },
        { provide: RoleService, useValue: roles },
        { provide: PermissionsService, useValue: permissions },
        { provide: CategoriesService, useValue: categories },
        { provide: TenantService, useValue: tenants },
      ],
    }).compile();
    app = module.createNestApplication();
    configureApp(app);
    await app.init();
    http = request(app.getHttpServer());
  });

  afterAll(() => app.close());

  beforeEach(() => {
    jest.clearAllMocks();
    auth.login.mockResolvedValue(newLogin());
    roles.findOneByIdAndTenant.mockResolvedValue({ role_id: 'r', tenant_id: 't1', permissions: [] });
    roles.permissionsOf.mockResolvedValue([]);
    jest.spyOn(UserModel, 'find').mockReturnValue({ exec: async () => [stored()] } as any);
    jest.spyOn(UserModel, 'findOne').mockReturnValue({ exec: async () => stored() } as any);
    jest.spyOn(UserModel.prototype, 'save').mockImplementation(async function () { return this; });
    update.mockImplementation((async () => stored()) as any);
    errorLog = jest.spyOn(Logger.prototype, 'error').mockImplementation();
  });

  describe('keeps passwords and tokens out of its answers', () => {
    const body = { first_name: 'Ann', last_name: 'Lee', user_email: 'ann@example.com', tenant_id: 't1' };
    it.each([
      ['the user list', () => http.get('/api/users')],
      ['one user', () => http.get('/api/users/ann@example.com')],
      ['a changed user', () => http.patch('/api/users/ann@example.com').send({ first_name: 'Ann' })],
      ['a new user', () => http.post('/api/users').send(body)],
    ])('%s', async (_name, send) => {
      const { status, text } = await send();
      expect(status).toBeLessThan(300);
      expect(text).toContain('ann@example.com');
      expect(text).not.toMatch(/HASH|TOKEN|123456|CODE|password_hash|access_token|otp|reset_code/);
    });
  });

  describe('refuses unexpected input', () => {
    it.each([
      ['a password hash', { password_hash: 'x' }],
      ['another tenant', { tenant_id: 't2' }],
      ['the deleted flag', { is_deleted: true }],
      ['another e-mail address', { user_email: 'eve@example.com' }],
      ['roles that are not text', { roles: [{ $ne: null }] }],
    ])('when changing a user: %s', async (_name, body) => {
      await http.patch('/api/users/ann@example.com').send(body).expect(400);
      expect(update).not.toHaveBeenCalled();
    });

    const query = { $ne: null };
    it.each([
      ['login name', '/api/auth/login', { loginId: query, password: 'x' }],
      ['login password', '/api/auth/login', { loginId: 'ann', password: query }],
      ['reset code', '/api/auth/reset-password', { user_email: 'ann@example.com', otp: query, password: 'secret1' }],
      ['role name', '/api/role', { role_name: query, tenant_id: 't1' }],
      ['role permissions', '/api/role', { role_name: 'r', tenant_id: 't1', permissions: [query] }],
      ['permission name', '/api/permissions', { permission_name: query, tenant_id: 't1' }],
      ['category key', '/api/categories/t1', { permission: '$where', documentLabel: 'x' }],
      ['tenant domain', '/api/tenants', { tenant_name: 'T', domain: query }],
    ])('a database query instead of text: %s', async (_name, path, body) => {
      await http.post(path).send(body).expect(400);
      for (const service of [auth, roles, permissions, categories, tenants]) {
        for (const method of Object.values(service)) expect(method).not.toHaveBeenCalled();
      }
    });

    it('a database query in the address', async () => {
      await http.get('/api/role?role[$ne]=x&tenant_id=t1').expect(400);
      expect(roles.findOneByIdAndTenant).not.toHaveBeenCalled();
    });

    it('moving a role to another tenant', () =>
      http.patch('/api/role/user').send({ tenant_id: 't2' }).expect(400));

    it.each([
      ['a new account', '/api/auth/register', { first_name: 'A', last_name: 'B', user_id: 'a', user_email: 'a@example.com', tenant_id: 't1' }],
      ['a password reset', '/api/auth/reset-password', { user_email: 'a@example.com', otp: '12345678' }],
      ['a user made by an admin', '/api/users', { first_name: 'A', last_name: 'B', user_email: 'a@example.com', tenant_id: 't1' }],
    ])('a weak password for %s', async (_name, path, body) => {
      await http.post(path).send({ ...body, password: 'k7Qw-zR2_vX' }).expect(400);
      await http.post(path).send({ ...body, password: 'password1234' }).expect(400);
      await http.post(path).send({ ...body, password: 'correct horse battery' }).expect(201);
    });

    it('text that is not JSON', () =>
      http.post('/api/auth/login').set('Content-Type', 'application/json').send('{').expect(400));
  });

  it('accepts what the web client sends', async () => {
    await http.post('/api/auth/login').send({ loginId: 'ann', password: 'secret1' }).expect(201);
    await http.post('/api/auth/reset-password').send({ user_email: 'a@example.com', otp: '12345678', password: 'correct horse battery' }).expect(201);
    await http.post('/api/role').send({ role_name: 'R', permissions: ['public'], description: '', tenant_id: 't1' }).expect(201);
    await http.patch('/api/role/r').send({ role_name: 'R', permissions: ['public'], description: '' }).expect(200);
    await http.get('/api/role?role=user&tenant_id=t1').expect(200);
    await http.post('/api/permissions').send({ permission_id: 'doc_hr', permission_name: 'HR', description: 'd', type: 'doc', tenant_id: 't1' }).expect(201);
    await http.patch('/api/permissions/doc_hr').send({ permission_name: 'HR', description: 'd', type: 'doc' }).expect(200);
    await http.post('/api/categories/t1').send({ permission: 'doc_r&d', documentLabel: 'R&D' }).expect(201);
    await http.patch('/api/categories/t1/doc_hr').send({ newKey: 'doc_people', newValue: 'People' }).expect(200);
    expect(categories.editCategory).toHaveBeenCalledWith('t1', 'doc_hr', 'doc_people', 'People');
    await http.post('/api/tenants').send({ tenant_name: 'T' }).expect(201);
    await http.patch('/api/tenants/t1').send({ tenant_name: 'T', plan_type: 'basic', max_users: 5 }).expect(200);
  });

  it('stores the password that an admin gives a new user, as a hash', async () => {
    let saved: any;
    jest.spyOn(UserModel.prototype, 'save').mockImplementation(async function () { return (saved = this); });
    await http.post('/api/users').send({
      first_name: 'A', last_name: 'B', user_email: 'a@example.com', tenant_id: 't1', password: 'correct horse battery',
    }).expect(201);
    expect(saved.password_hash).toMatch(/^\$argon2id\$/);
  });

  it('uses the address of the visitor, not one the visitor claims', async () => {
    const send = () => http.post('/api/auth/login').set('X-Forwarded-For', '203.0.113.7').send({ loginId: 'a', password: 'b' });
    await send();
    expect(auth.login.mock.calls[0][1]).toMatch(/127\.0\.0\.1$/);
    process.env.TRUST_PROXY = '1';
    configureProxy(app);
    await send();
    delete process.env.TRUST_PROXY;
    configureProxy(app);
    expect(auth.login.mock.calls[1][1]).toBe('203.0.113.7');
  });

  describe('login cookies', () => {
    const login = () => http.post('/api/auth/login').send({ loginId: 'ann', password: 'x' });
    const cookies = (response: request.Response) => response.headers['set-cookie'] as unknown as string[];
    afterEach(() => delete process.env.APP_URL);

    it('cannot be read by scripts, and the answer does not contain them', async () => {
      const response = await login();
      expect(response.text).not.toMatch(/ACCESS|REFRESH/);
      expect(response.headers['cache-control']).toBe('no-store');
      const [access, refresh] = cookies(response);
      expect(access).toMatch(/^itsm_access=ACCESS; Max-Age=900; .*HttpOnly; SameSite=Lax$/);
      expect(refresh).toMatch(/^itsm_refresh=REFRESH; .*HttpOnly; SameSite=Lax$/);
    });

    it('are limited to encrypted connections and one address outside localhost', async () => {
      process.env.APP_URL = 'https://app.example.com';
      for (const cookie of cookies(await login())) {
        expect(cookie).toMatch(/^__Host-itsm_/);
        expect(cookie).toContain('Secure');
        expect(cookie).toContain('Path=/;');
        expect(cookie).not.toContain('Domain');
      }
    });

    it('are removed when the session cannot be continued, and at logout', async () => {
      auth.renew.mockResolvedValue(null);
      for (const response of [await http.post('/api/auth/refresh').expect(401), await http.post('/api/auth/logout').expect(200)]) {
        expect(cookies(response).join()).toMatch(/itsm_access=;.*1970.*itsm_refresh=;.*1970/);
      }
    });

    it('stay when the database is down, so that nobody is logged out by a short failure', async () => {
      auth.renew.mockRejectedValue(new Error('down'));
      expect(cookies(await http.post('/api/auth/refresh').expect(500))).toBeUndefined();
    });
  });

  describe('changes', () => {
    const send = (headers: Record<string, string>) => http.post('/api/auth/logout').set(headers);
    const cookie = 'other=1; itsm_refresh=REFRESH';

    it('are accepted from the address of the app, and from programs without a login cookie', async () => {
      await send({ Origin: 'http://localhost:4200', Cookie: cookie }).expect(200);
      expect(auth.logout).toHaveBeenCalledWith({ access: undefined, refresh: 'REFRESH' });
      await send({}).expect(200);
    });

    it.each([
      ['another website', { Origin: 'https://evil.example', Cookie: cookie }],
      ['another website without a cookie', { Origin: 'https://evil.example' }],
      ['another port', { Origin: 'http://localhost:4201', Cookie: cookie }],
      ['a hidden sender', { Origin: 'null', Cookie: cookie }],
      ['a login cookie without a sender', { Cookie: cookie }],
    ])('are refused from %s', async (_name, headers) => {
      await send(headers as any).expect(403);
      expect(auth.logout).not.toHaveBeenCalled();
    });
  });

  it('answers an unexpected error with a reference that is in the log, not with the details', async () => {
    auth.login.mockRejectedValue(new Error('connect ECONNREFUSED db.internal:27017'));
    const { body } = await http.post('/api/auth/login').send({ loginId: 'ann', password: 'x' }).expect(500);
    expect(JSON.stringify(body)).not.toContain('db.internal');
    expect(body.reference).toMatch(/^[0-9a-f]{8}$/);
    expect(body.message).toContain(body.reference);
    const logged = JSON.stringify(errorLog.mock.calls);
    expect(logged).toContain(body.reference);
    expect(logged).toContain('db.internal');
  });
});
