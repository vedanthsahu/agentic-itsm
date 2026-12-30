import { INestApplication, Logger } from '@nestjs/common';
import { getConnectionToken } from '@nestjs/mongoose';
import { Test } from '@nestjs/testing';
import { generateKeyPairSync } from 'crypto';
import { Connection } from 'mongoose';
import * as request from 'supertest';
import { hashPassword } from '../passwords/passwords';

// The whole admin API with a real MongoDB, two tenants and one person of each kind. Needs MONGO_TEST_URI
const uri = process.env.MONGO_TEST_URI;
const describeWithMongo = uri ? describe : describe.skip;
const APP = 'http://localhost:4200';

const PEOPLE = {
  user: { tenant_id: 't1', roles: ['user'] },
  admin: { tenant_id: 't1', roles: ['office'] },
  boss: { tenant_id: 't1', roles: ['boss'] },
  other: { tenant_id: 't2', roles: ['user'] },
};
type Name = keyof typeof PEOPLE;

describeWithMongo('who may do what in the admin API', () => {
  let app: INestApplication;
  let db: Connection;
  let passwordHash: string;
  const agents = {} as Record<Name, ReturnType<typeof request.agent>>;

  const send = (who: Name | null, method: 'get' | 'post' | 'patch' | 'delete', path: string, body?: object) => {
    const call = (who ? agents[who] : request(app.getHttpServer()))[method](`/api${path}`).set('Origin', APP);
    return body ? call.send(body) : call;
  };
  const stored = (user: string) => db.collection('users').findOne({ user_email: `${user}@example.com` });
  const role = (role_id: string, tenant_id: string) => db.collection('roles').findOne({ role_id, tenant_id });
  const newUser = (more: object = {}) => ({
    first_name: 'New', last_name: 'Person', user_email: 'new@example.com', user_id: 'new', tenant_id: 't1', roles: ['user'], ...more,
  });

  beforeAll(async () => {
    const { privateKey } = generateKeyPairSync('ec', { namedCurve: 'P-256' });
    Object.assign(process.env, {
      MONGO_URI: `${uri.replace(/\/$/, '')}/access_spec_${process.pid}`,
      JWT_SECRET: '6f1d0c2b9a7e4853b1c6d2e8f4a09b7c',
      LOGIN_PRIVATE_KEY: privateKey.export({ type: 'pkcs8', format: 'der' }).toString('base64'),
      APP_URL: APP,
    });
    delete process.env.ALLOW_SIGN_UP;
    const { AppModule } = await import('../../app.module');
    const { configureApp } = await import('../../app.setup');
    app = (await Test.createTestingModule({ imports: [AppModule] }).compile()).createNestApplication();
    configureApp(app);
    await app.init();
    db = app.get(getConnectionToken());
    passwordHash = await hashPassword('right');
  }, 120_000);

  afterAll(async () => {
    await db?.dropDatabase();
    await app?.close();
  });

  beforeEach(async () => {
    jest.spyOn(Logger.prototype, 'warn').mockImplementation();
    jest.spyOn(console, 'log').mockImplementation();
    const names = ['users', 'roles', 'permissions', 'tenants', 'category', 'models', 'sessions', 'login_attempts'];
    for (const name of names) await db.collection(name).deleteMany({});
    const tenant = (tenant_id: string) => ({
      tenant_id, tenant_name: `Tenant ${tenant_id}`, is_deleted: false, users: [], billing_info: { billing_email: `${tenant_id}@bill.example` },
    });
    await db.collection('tenants').insertMany([tenant('t1'), tenant('t2')]);
    await db.collection('roles').insertMany([
      { role_id: 'user', role_name: 'User', tenant_id: 't1', permissions: ['public'] },
      { role_id: 'office', role_name: 'Office', tenant_id: 't1', permissions: ['public', 'tenant_admin'] },
      { role_id: 'boss', role_name: 'Boss', tenant_id: 't1', permissions: ['public', 'super_admin'] },
      { role_id: 'user', role_name: 'User of t2', tenant_id: 't2', permissions: ['public'] },
      { role_id: 'only_t2', role_name: 'Only t2', tenant_id: 't2', permissions: ['public'] },
    ]);
    await db.collection('permissions').insertMany([
      { permission_id: 'doc_hr', permission_name: 'HR', tenant_id: 't1', is_deleted: false },
      { permission_id: 'doc_hr', permission_name: 'HR of t2', tenant_id: 't2', is_deleted: false },
    ]);
    await db.collection('category').insertMany([
      { tenant_id: 't1', categories: { doc_hr: 'HR' } }, { tenant_id: 't2', categories: { doc_hr: 'HR of t2' } },
    ]);
    await db.collection('users').insertMany(Object.entries(PEOPLE).map(([name, person]) => ({
      user_id: name, user_email: `${name}@example.com`, first_name: name, last_name: 'Test', ...person,
      password_hash: passwordHash, is_active: true, is_deleted: false,
    })));
    for (const name of Object.keys(PEOPLE) as Name[]) {
      agents[name] = request.agent(app.getHttpServer());
      await agents[name].post('/api/auth/login').set('Origin', APP).send({ loginId: name, password: 'right' }).expect(201);
    }
  });
  afterEach(() => jest.restoreAllMocks());

  const ADMIN_ROUTES: [any, string][] = [
    ['get', '/users'], ['post', '/users'], ['get', '/users/other@example.com'], ['patch', '/users/user@example.com'],
    ['delete', '/users/other@example.com'], ['get', '/role/all'], ['get', '/role?role=user&tenant_id=t1'], ['post', '/role'],
    ['patch', '/role/user'], ['delete', '/role/user'], ['get', '/permissions'], ['post', '/permissions'],
    ['patch', '/permissions/doc_hr'], ['delete', '/permissions/doc_hr'], ['delete', '/permissions/doc_hr/hard'],
    ['post', '/categories/t1'], ['patch', '/categories/t1/doc_hr'], ['delete', '/categories/t1/doc_hr'],
    ['get', '/tenants'], ['get', '/tenants/t1'],
  ];
  const SUPER_ROUTES: [any, string][] = [
    ['post', '/tenants'], ['patch', '/tenants/t1'], ['delete', '/tenants/t1'], ['delete', '/tenants/t1/hard'],
    ['get', '/models'], ['post', '/models'], ['get', '/models/m'], ['patch', '/models/m'], ['delete', '/models/m'], ['delete', '/models/m/hard'],
  ];

  it('nobody without a login, and nothing for people without the permission', async () => {
    const everything = () => Promise.all(['users', 'roles', 'permissions', 'tenants', 'category']
      .map((name) => db.collection(name).find().sort({ _id: 1 }).toArray()));
    const before = JSON.stringify(await everything());
    for (const [method, path] of [...ADMIN_ROUTES, ...SUPER_ROUTES]) {
      expect([method, path, (await send(null, method, path)).status]).toEqual([method, path, 401]);
      expect([method, path, (await send('user', method, path)).status]).toEqual([method, path, 403]);
    }
    for (const [method, path] of SUPER_ROUTES) {
      expect([method, path, (await send('admin', method, path)).status]).toEqual([method, path, 403]);
    }
    expect(JSON.stringify(await everything())).toBe(before);
  });

  describe('a tenant admin', () => {
    it('sees only the own tenant', async () => {
      const text = async (path: string) => (await send('admin', 'get', path).expect(200)).text;
      expect(await text('/users')).toContain('user@example.com');
      expect(await text('/users')).not.toContain('other@example.com');
      expect(await text('/role/all')).not.toContain('t2');
      expect(await text('/permissions')).not.toContain('t2');
      expect(JSON.parse(await text('/tenants')).map((tenant: any) => tenant.tenant_id)).toEqual(['t1']);
    });

    it.each([
      ['get', '/users/other@example.com'], ['patch', '/users/other@example.com', { first_name: 'X' }], ['delete', '/users/other@example.com'],
      ['post', '/users', newUser({ tenant_id: 't2' })],
      ['get', '/role?role=user&tenant_id=t2'], ['post', '/role', { role_name: 'R', tenant_id: 't2' }],
      ['patch', '/role/only_t2', { role_name: 'X' }], ['delete', '/role/only_t2'],
      ['patch', '/role/user?tenant_id=t2', { role_name: 'X' }], ['delete', '/role/user?tenant_id=t2'],
      ['post', '/permissions', { permission_name: 'P', tenant_id: 't2' }],
      ['get', '/tenants/t2'], ['get', '/categories/t2'], ['post', '/categories/t2', { permission: 'doc_x', documentLabel: 'X' }],
      ['patch', '/categories/t2/doc_hr', { newKey: 'doc_hr', newValue: 'X' }], ['delete', '/categories/t2/doc_hr'],
    ])('finds nothing of another tenant: %s %s', async (...[method, path, body]: any[]) => {
      await send('admin', method, path, body).expect(404);
      expect(await stored('other')).toMatchObject({ first_name: 'other', is_deleted: false });
      expect(await db.collection('users').countDocuments()).toBe(4);
      expect(await db.collection('roles').countDocuments({ tenant_id: 't2' })).toBe(2);
      expect(await role('user', 't2')).toMatchObject({ role_name: 'User of t2' });
      expect(await db.collection('category').findOne({ tenant_id: 't2' })).toMatchObject({ categories: { doc_hr: 'HR of t2' } });
    });

    it('changes the own role or permission when another tenant has one with the same name', async () => {
      await db.collection('roles').deleteOne({ role_id: 'user', tenant_id: 't1' });
      await send('admin', 'post', '/role', { role_name: 'User', tenant_id: 't1', permissions: ['public'] }).expect(201);
      await send('admin', 'patch', '/role/user', { role_name: 'Changed' }).expect(200);
      expect((await role('user', 't1')).role_name).toBe('Changed');
      expect((await role('user', 't2')).role_name).toBe('User of t2');
      await db.collection('permissions').deleteOne({ tenant_id: 't1' });
      await send('admin', 'patch', '/permissions/doc_hr', { permission_name: 'X' }).expect(404);
      await send('admin', 'delete', '/permissions/doc_hr').expect(404);
      await send('admin', 'delete', '/permissions/doc_hr/hard').expect(404);
      expect(await db.collection('permissions').findOne({ tenant_id: 't2' })).toMatchObject({ permission_name: 'HR of t2', is_deleted: false });
    });

    it('manages the people of the own tenant', async () => {
      await send('admin', 'post', '/users', newUser()).expect(201);
      await send('admin', 'patch', '/users/new@example.com', { roles: ['user', 'office'] }).expect(200);
      expect((await stored('new')).roles).toEqual(['user', 'office']);
      await send('admin', 'delete', '/users/new@example.com').expect(200);
      expect((await stored('new')).is_deleted).toBe(true);
    });

    it.each([
      ['by a new role', 'post', '/role', { role_name: 'R', tenant_id: 't1', permissions: ['super_admin'] }],
      ['by a changed role', 'patch', '/role/user', { permissions: ['public', 'super_admin'] }],
      ['by giving the role away', 'patch', '/users/admin@example.com', { roles: ['boss'] }],
      ['by a new person', 'post', '/users', newUser({ roles: ['boss'] })],
    ])('cannot create a super admin %s', async (_name, method: any, path: string, body: object) => {
      await send('admin', method, path, body).expect(403);
      const powerful = await db.collection('roles').find({ permissions: 'super_admin' }).toArray();
      expect(powerful.map((found) => found.role_id)).toEqual(['boss']);
      expect(await db.collection('users').countDocuments({ roles: 'boss' })).toBe(1);
    });

    it('cannot change or delete a super admin or their role', async () => {
      await send('admin', 'patch', '/users/boss@example.com', { is_active: false }).expect(403);
      await send('admin', 'patch', '/users/boss@example.com', { roles: ['user'] }).expect(403);
      await send('admin', 'delete', '/users/boss@example.com').expect(403);
      await send('admin', 'patch', '/role/boss', { permissions: ['public'] }).expect(403);
      await send('admin', 'delete', '/role/boss').expect(403);
      expect(await stored('boss')).toMatchObject({ is_active: true, is_deleted: false, roles: ['boss'] });
      expect((await role('boss', 't1')).permissions).toContain('super_admin');
    });

    it('cannot give roles that the tenant does not have', async () => {
      await send('admin', 'patch', '/users/user@example.com', { roles: ['only_t2'] }).expect(400);
      await send('admin', 'post', '/users', newUser({ roles: ['nothing'] })).expect(400);
    });
  });

  it('a super admin manages all tenants', async () => {
    expect((await send('boss', 'get', '/users').expect(200)).text).toContain('other@example.com');
    expect((await send('boss', 'get', '/tenants').expect(200)).body).toHaveLength(2);
    expect((await send('boss', 'get', '/role/all?tenant_id=t2').expect(200)).body).toHaveLength(2);
    await send('boss', 'patch', '/role/user?tenant_id=t2', { role_name: 'Changed' }).expect(200);
    expect((await role('user', 't2')).role_name).toBe('Changed');
    expect((await role('user', 't1')).role_name).toBe('User');
    await send('boss', 'patch', '/users/other@example.com', { roles: ['only_t2'] }).expect(200);
    await send('boss', 'post', '/categories/t2', { permission: 'doc_x', documentLabel: 'X' }).expect(201);
    await send('boss', 'get', '/models').expect(200);
    await send('boss', 'post', '/tenants', { tenant_name: 'Third' }).expect(201);
  });

  it('everyone sees and changes their own profile, and nothing else in it', async () => {
    expect((await send('user', 'get', '/auth/profile').expect(200)).body).toEqual({ tenant_name: 'Tenant t1', roles: ['User'] });
    const { body } = await send('user', 'patch', '/auth/profile', { first_name: 'Ann', last_name: 'Lee' }).expect(200);
    expect(body).toEqual({ first_name: 'Ann', last_name: 'Lee' });
    expect(await stored('user')).toMatchObject({ first_name: 'Ann', last_name: 'Lee' });
    for (const more of [{ roles: ['boss'] }, { tenant_id: 't2' }, { is_active: true }]) {
      await send('user', 'patch', '/auth/profile', { first_name: 'Eve', ...more }).expect(400);
    }
    expect((await stored('user')).first_name).toBe('Ann');
    await send(null, 'patch', '/auth/profile', { first_name: 'X' }).expect(401);
    await send('user', 'get', '/categories/t1').expect(200);
    await send('user', 'get', '/categories/t2').expect(404);
  });

  describe('signing up', () => {
    const register = (tenant_id: string) => send(null, 'post', '/auth/register', {
      first_name: 'New', last_name: 'Person', user_id: 'new', user_email: 'new@example.com', password: 'correct horse battery', tenant_id,
    });
    afterEach(() => delete process.env.ALLOW_SIGN_UP);

    it('is closed unless it was switched on, and then tells nothing about tenants', async () => {
      expect((await send(null, 'get', '/auth/sign-up').expect(200)).body).toEqual({ open: false, tenants: [] });
      await register('t1').expect(403);
      expect(await stored('new')).toBeNull();
    });

    it('creates an ordinary user of an existing tenant', async () => {
      process.env.ALLOW_SIGN_UP = 'true';
      const { body } = await send(null, 'get', '/auth/sign-up').expect(200);
      expect(body).toEqual({ open: true, tenants: [{ tenant_id: 't1', tenant_name: 'Tenant t1' }, { tenant_id: 't2', tenant_name: 'Tenant t2' }] });
      await register('missing').expect(404);
      expect(await stored('new')).toBeNull();
      await register('t1').expect(201);
      expect((await stored('new')).roles).toEqual(['user']);
    });
  });

  it('the first admin is created on the server, not through the API', async () => {
    const { createFirstAdmin } = await import('../../setup/first-admin');
    const person = { tenantName: 'New Company', email: 'First@Example.com', firstName: 'First', lastName: 'Admin' };
    const { tenant_id, password } = await createFirstAdmin(app, person);
    const first = request.agent(app.getHttpServer());
    const { body } = await first.post('/api/auth/login').set('Origin', APP).send({ loginId: 'first@example.com', password }).expect(201);
    expect(body.user).toMatchObject({ tenant_id, roles: ['admin'] });
    expect((await first.get('/api/users').expect(200)).text).toContain('other@example.com');
    expect((await first.get('/api/permissions').expect(200)).body.length).toBeGreaterThan(5);
    const tenants = await db.collection('tenants').countDocuments();
    await expect(createFirstAdmin(app, person)).rejects.toThrow('already exists');
    expect(await db.collection('tenants').countDocuments()).toBe(tenants);
  });
});
