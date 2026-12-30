import { INestApplication, Logger } from '@nestjs/common';
import { getConnectionToken } from '@nestjs/mongoose';
import { Test } from '@nestjs/testing';
import { generateKeyPairSync } from 'crypto';
import { Connection } from 'mongoose';
import * as request from 'supertest';
import { hashPassword } from '../common/passwords/passwords';

// The whole admin API with a real MongoDB. Like login-security.mongo.spec.ts, it needs MONGO_TEST_URI
const uri = process.env.MONGO_TEST_URI;
const describeWithMongo = uri ? describe : describe.skip;
const APP = 'http://localhost:4200';

describeWithMongo('logging in, continuing and logging out', () => {
  let app: INestApplication;
  let db: Connection;
  let passwordHash: string;

  /** Keeps cookies like a browser. */
  const browser = () => {
    const agent = request.agent(app.getHttpServer());
    return {
      login: (password = 'right') => agent.post('/api/auth/login').set('Origin', APP).send({ loginId: 'ann', password }),
      refresh: () => agent.post('/api/auth/refresh').set('Origin', APP),
      logout: () => agent.post('/api/auth/logout').set('Origin', APP),
      me: () => agent.get('/api/auth/me'),
      categories: () => agent.get('/api/categories/t1'),
      jar: agent.jar,
    };
  };
  const cookie = (from: ReturnType<typeof browser>, name: string) =>
    from.jar.getCookie(name, { path: '/', domain: '127.0.0.1', secure: false, script: false } as any)?.value;

  beforeAll(async () => {
    const { privateKey } = generateKeyPairSync('ec', { namedCurve: 'P-256' });
    Object.assign(process.env, {
      MONGO_URI: `${uri.replace(/\/$/, '')}/login_sessions_spec_${process.pid}`,
      JWT_SECRET: '6f1d0c2b9a7e4853b1c6d2e8f4a09b7c',
      LOGIN_PRIVATE_KEY: privateKey.export({ type: 'pkcs8', format: 'der' }).toString('base64'),
      APP_URL: APP,
    });
    // Loaded after the settings above, which it checks at once
    const { AppModule } = await import('../app.module');
    const { configureApp } = await import('../app.setup');
    app = (await Test.createTestingModule({ imports: [AppModule] }).compile()).createNestApplication();
    configureApp(app);
    await app.init();
    db = app.get(getConnectionToken());
    passwordHash = await hashPassword('right');
  }, 120_000); // compiles the whole API

  afterAll(async () => {
    await db?.dropDatabase();
    await app?.close();
  });

  beforeEach(async () => {
    jest.spyOn(Logger.prototype, 'warn').mockImplementation();
    jest.spyOn(console, 'log').mockImplementation();
    for (const name of ['users', 'roles', 'sessions', 'loginattempts']) await db.collection(name).deleteMany({});
    await db.collection('roles').insertMany([
      { role_id: 'user', role_name: 'User', tenant_id: 't1', permissions: ['public', 'new_chat'] },
      { role_id: 'helper', role_name: 'Helper', tenant_id: 't1', permissions: ['public', 'upload_document'] },
      { role_id: 'user', role_name: 'User', tenant_id: 't2', permissions: ['super_admin'] },
    ]);
    await db.collection('users').insertOne({
      user_id: 'ann', user_email: 'ann@example.com', first_name: 'Ann', last_name: 'Lee', tenant_id: 't1',
      roles: ['user', 'helper', 'gone'], password_hash: passwordHash, is_active: true, is_deleted: false,
    });
  });
  afterEach(() => jest.restoreAllMocks());

  it('knows who is logged in, without giving away private data', async () => {
    const ann = browser();
    await ann.me().expect(401);
    const { body: login } = await ann.login().expect(201);
    const { body: me } = await ann.me().expect(200);
    expect(me.user).toEqual(login.user);
    expect(me.user).toMatchObject({ user_email: 'ann@example.com', tenant_id: 't1', roles: ['user', 'helper', 'gone'] });
    expect(me.user.permissions.sort()).toEqual(['new_chat', 'public', 'upload_document']);
    expect(JSON.stringify([login, me])).not.toMatch(/password|argon2|token|hash|version/);
    await ann.categories().expect(200);
  });

  it('continues with the same session when the short-lived token is gone', async () => {
    const ann = browser();
    const { body: login } = await ann.login();
    ann.jar.setCookie('itsm_access=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/', '127.0.0.1');
    await ann.me().expect(401);
    const { body } = await ann.refresh().expect(200);
    expect(body.user.session_id).toBe(login.user.session_id);
    await ann.me().expect(200);
  });

  it('works at once after logging out, also for a copy of the cookies', async () => {
    const ann = browser();
    await ann.login();
    const copied = `itsm_access=${cookie(ann, 'itsm_access')}; itsm_refresh=${cookie(ann, 'itsm_refresh')}`;
    expect(copied).not.toContain('undefined');
    const thief = request(app.getHttpServer());
    await thief.get('/api/auth/me').set('Cookie', copied).expect(200);
    await ann.logout().expect(200);
    await thief.get('/api/auth/me').set('Cookie', copied).expect(401);
    await thief.post('/api/auth/refresh').set('Origin', APP).set('Cookie', copied).expect(401);
    await ann.me().expect(401);
  });

  it('applies changed roles and disabled accounts at the next request', async () => {
    const ann = browser();
    await ann.login();
    await db.collection('users').updateOne({ user_id: 'ann' }, { $set: { roles: ['user'] } });
    expect((await ann.me()).body.user.permissions).toEqual(['public', 'new_chat']);
    await db.collection('users').updateOne({ user_id: 'ann' }, { $set: { is_active: false } });
    await ann.me().expect(401);
    await ann.refresh().expect(401);
    await db.collection('users').updateOne({ user_id: 'ann' }, { $set: { is_active: true } });
    await ann.me().expect(401);
  });

  it('ends every session after a password reset', async () => {
    const [laptop, phone] = [browser(), browser()];
    await laptop.login();
    await phone.login();
    const log = jest.spyOn(console, 'log');
    const http = request(app.getHttpServer());
    await http.post('/api/auth/forgot-password').send({ user_email: 'ann@example.com' }).expect(201);
    const codeLine = () => log.mock.calls.map(([text]) => String(text)).find((text) => /: \d{8}$/.test(text));
    for (let i = 0; i < 100 && !codeLine(); i++) await new Promise((done) => setTimeout(done, 20));
    await http
      .post('/api/auth/reset-password')
      .send({ user_email: 'ann@example.com', otp: codeLine().slice(-8), password: 'a brand new secret' })
      .expect(201);
    await laptop.me().expect(401);
    await phone.refresh().expect(401);
    await phone.login('a brand new secret').expect(201);
    await phone.me().expect(200);
  });
});
