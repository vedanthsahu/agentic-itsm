import { Logger } from '@nestjs/common';
import * as bcrypt from 'bcryptjs';
import { connect, connection, disconnect, model } from 'mongoose';
import { User, UserSchema } from '../users/schemas/user.schema';
import { UsersService } from '../users/user.service';
import { AuthService } from './auth.service';
import { LoginLimitsService } from './login-limits.service';
import { LoginAttempt, LoginAttemptSchema } from './schemas/login-attempt.schema';

// These rules must hold when requests arrive together, which only a real MongoDB can show. Run them with
//   MONGO_TEST_URI=mongodb://localhost:27017 npm test
// They use a database of their own and delete it afterwards.
const uri = process.env.MONGO_TEST_URI;
const describeWithMongo = uri ? describe : describe.skip;

describeWithMongo('login security with MongoDB', () => {
  const UserModel = model<User>('LoginSpecUser', UserSchema, 'users');
  const AttemptModel = model<LoginAttempt>('LoginSpecAttempt', LoginAttemptSchema, 'login_attempts');
  const limits = new LoginLimitsService(AttemptModel as any);
  const users = new UsersService(UserModel as any);
  let auth: AuthService;
  let codes: string[];
  let log: jest.SpyInstance;

  const stored = () => UserModel.findOne({ user_email: 'ann@example.com' }).lean<any>();
  const login = (password: string, loginId = 'ann@example.com', address = '10.0.0.1') =>
    auth.login({ loginId, password }, address).then(() => 200, (error) => error.getStatus());
  const reset = (otp: string, password = 'a brand new secret') =>
    auth.resetPassword({ user_email: 'ann@example.com', otp, password }, '10.0.0.1').then(() => 200, (error) => error.getStatus());
  const requestCode = async () => {
    const before = codes.length;
    await auth.forgotPassword({ user_email: 'ann@example.com' }, '10.0.0.1');
    while (codes.length === before) await new Promise((done) => setTimeout(done, 5));
    return codes[codes.length - 1];
  };
  const wrong = (code: string) => (code === '11111111' ? '22222222' : '11111111');
  const count = (results: number[], status: number) => results.filter((result) => result === status).length;

  beforeAll(async () => {
    process.env.JWT_SECRET = '6f1d0c2b9a7e4853b1c6d2e8f4a09b7c';
    await connect(uri, { dbName: `login_spec_${process.pid}` });
    await Promise.all([UserModel.init(), AttemptModel.init()]);
  });

  afterAll(async () => {
    await connection.dropDatabase();
    await disconnect();
  });

  beforeEach(async () => {
    await Promise.all([UserModel.deleteMany({}), AttemptModel.deleteMany({})]);
    await UserModel.create({
      user_id: 'ann', user_email: 'ann@example.com', first_name: 'Ann', last_name: 'Lee', tenant_id: 't1',
      password_hash: await bcrypt.hash('right', 4),
    } as any);
    codes = [];
    log = jest.spyOn(console, 'log').mockImplementation((text) => void codes.push(/\d{8}/.exec(text)[0]));
    auth = new AuthService(
      users, {} as any, { create: async () => ({ _id: 's1' }) } as any,
      { findOneByIdAndTenant: async () => ({ permissions: [] }) } as any, { get: () => undefined } as any, {} as any, limits,
    );
  });

  afterEach(() => log.mockRestore());

  it('upgrades an old password at the next login', async () => {
    expect(await login('right')).toBe(200);
    expect((await stored()).password_hash).toMatch(/^\$argon2id\$/);
    expect(await login('right')).toBe(200);
  });

  it('refuses people who are disabled', async () => {
    await UserModel.updateOne({ user_id: 'ann' }, { is_active: false });
    expect(await login('right')).toBe(401);
  });

  it('checks only 5 passwords for an account, even when 20 arrive together', async () => {
    const results = await Promise.all(Array.from({ length: 20 }, (_, i) => login(`guess ${i}`)));
    expect([count(results, 401), count(results, 429)]).toEqual([5, 15]);
    expect(await login('right')).toBe(429);
    expect(await login('right', 'ann')).toBe(429);
  });

  it('limits unknown accounts in the same way', async () => {
    const results = [];
    for (let i = 0; i < 6; i++) results.push(await login('x', 'nobody@example.com'));
    expect(results).toEqual([401, 401, 401, 401, 401, 429]);
  });

  it('allows tries again after the wait, which refused tries do not extend', async () => {
    for (let i = 0; i < 5; i++) await login('wrong');
    const [{ expires_at }] = await AttemptModel.find({ count: 5 }).sort({ expires_at: 1 });
    expect(expires_at.getTime() - Date.now()).toBeLessThanOrEqual(15 * 60 * 1000);
    await login('wrong');
    expect(await AttemptModel.countDocuments({ expires_at })).toBeGreaterThan(0);
    await AttemptModel.updateMany({}, { expires_at: new Date(Date.now() - 1) });
    expect(await login('right')).toBe(200);
  });

  it('forgets earlier mistakes after a successful login', async () => {
    for (let round = 0; round < 3; round++) {
      for (let i = 0; i < 4; i++) expect(await login('wrong')).toBe(401);
      expect(await login('right')).toBe(200);
    }
  });

  it('stops an address after 50 failed logins across accounts, but does not count successes', async () => {
    for (let i = 0; i < 10; i++) expect(await login('right')).toBe(200);
    const results = await Promise.all(Array.from({ length: 60 }, (_, i) => login('x', `user${i}`)));
    expect([count(results, 401), count(results, 429)]).toEqual([50, 10]);
    expect(await login('right', 'ann', '10.0.0.2')).toBe(200);
  });

  it('keeps no names or addresses in the counters', async () => {
    await login('wrong');
    expect(JSON.stringify(await AttemptModel.find().lean())).not.toMatch(/ann|10\.0\.0\.1/);
  });

  it('changes the password with the right code, once, and lifts the login limit', async () => {
    for (let i = 0; i < 6; i++) await login('wrong');
    const code = await requestCode();
    expect((await stored()).password_hash).toMatch(/^\$2/);
    const results = await Promise.all([reset(code), reset(code)]);
    expect(results.sort()).toEqual([200, 400]);
    expect(await login('a brand new secret')).toBe(200);
    expect(await login('right')).toBe(401);
    expect(await stored()).not.toHaveProperty('reset_code_hash');
  });

  it('ends a code after 5 wrong tries, even when they arrive together', async () => {
    const code = await requestCode();
    await Promise.all(Array.from({ length: 5 }, () => reset(wrong(code))));
    expect(await reset(code)).toBe(400);
    expect(await reset(await requestCode())).toBe(200);
  });

  it('refuses an expired code and an older code', async () => {
    const older = await requestCode();
    const code = await requestCode();
    if (older !== code) expect(await reset(older)).toBe(400);
    await UserModel.updateOne({ user_id: 'ann' }, { reset_code_expires_at: new Date(Date.now() - 1) });
    expect(await reset(code)).toBe(400);
  });

  it('gives the same answer for every failed reset', async () => {
    const answer = (user_email: string, otp: string) =>
      auth.resetPassword({ user_email, otp, password: 'a brand new secret' }, '10.0.0.1').catch((error) => error.getResponse());
    const noCode = await answer('ann@example.com', '11111111');
    const code = await requestCode();
    expect(await answer('ann@example.com', wrong(code))).toEqual(noCode);
    expect(await answer('nobody@example.com', '11111111')).toEqual(noCode);
  });
});
