import { Logger } from '@nestjs/common';
import { connect, connection, disconnect, model, Types } from 'mongoose';
import { Session, SessionSchema } from './schemas/session.schema';
import { SessionService } from './session.service';

// Like login-security.mongo.spec.ts, these need MONGO_TEST_URI
const uri = process.env.MONGO_TEST_URI;
const describeWithMongo = uri ? describe : describe.skip;

describeWithMongo('sessions with MongoDB', () => {
  const SessionModel = model<Session>('SessionSpec', SessionSchema, 'sessions');
  const sessions = new SessionService(SessionModel as any);
  const user = { _id: new Types.ObjectId(), session_version: 3 };
  let warn: jest.SpyInstance;

  const active = async (id: unknown) => !!(await sessions.findActive(String(id)));
  const afterOverlap = () => SessionModel.updateMany({}, { renewed_at: new Date(Date.now() - 11_000) });

  beforeAll(async () => {
    await connect(uri, { dbName: `session_spec_${process.pid}` });
    await SessionModel.init();
  });
  afterAll(async () => {
    await connection.dropDatabase();
    await disconnect();
  });
  beforeEach(async () => {
    await SessionModel.deleteMany({});
    warn = jest.spyOn(Logger.prototype, 'warn').mockImplementation();
  });
  afterEach(() => warn.mockRestore());

  it('lasts 7 days, which renewals do not extend, and stores no token', async () => {
    const { session, token } = await sessions.start(user);
    const days = (session.expires_at.getTime() - Date.now()) / 86_400_000;
    expect(days).toBeCloseTo(7, 2);
    expect(session.version).toBe(3);
    const renewed = await sessions.renew(token);
    expect(renewed.session.expires_at).toEqual(session.expires_at);
    const stored = JSON.stringify(await SessionModel.find().lean());
    for (const part of [...token.split('.'), ...renewed.token.split('.')]) expect(stored).not.toContain(part);
  });

  it('replaces the token at each use', async () => {
    const { session, token } = await sessions.start(user);
    const second = await sessions.renew(token);
    const third = await sessions.renew(second.token);
    expect(new Set([token, second.token, third.token]).size).toBe(3);
    expect(third.session._id).toEqual(session._id);
  });

  it('ends the session for everybody when an old token is used again', async () => {
    const { session, token } = await sessions.start(user);
    const { token: next } = await sessions.renew(token);
    await afterOverlap();
    expect(await sessions.renew(token)).toBeNull();
    expect(await active(session._id)).toBe(false);
    expect(await sessions.renew(next)).toBeNull();
    expect(warn).toHaveBeenCalledTimes(1);
    expect(warn.mock.calls[0][0]).not.toContain(token);
  });

  it('gives one new token when several tabs renew together, and the session goes on', async () => {
    const { session, token } = await sessions.start(user);
    const results = await Promise.all(Array.from({ length: 10 }, () => sessions.renew(token)));
    expect(results.filter((result) => result?.token)).toHaveLength(1);
    expect(results.filter((result) => result === null)).toHaveLength(0);
    expect(await active(session._id)).toBe(true);
  });

  it('ignores invented tokens', async () => {
    const { session } = await sessions.start(user);
    for (const token of ['', '.', 'x', `${session._id}.x`]) expect(await sessions.renew(token)).toBeNull();
    expect(await active(session._id)).toBe(true);
  });

  it('refuses expired and ended sessions', async () => {
    const expired = await sessions.start(user);
    await SessionModel.updateOne({ _id: expired.session._id }, { expires_at: new Date(Date.now() - 1) });
    const ended = await sessions.start(user);
    await sessions.end(ended.session._id);
    for (const { session, token } of [expired, ended]) {
      expect(await active(session._id)).toBe(false);
      expect(await sessions.renew(token)).toBeNull();
    }
  });

  it('logs out one device, even with a token that was just replaced', async () => {
    const here = await sessions.start(user);
    const there = await sessions.start(user);
    await sessions.renew(here.token);
    await sessions.endByToken(here.token);
    expect(await active(here.session._id)).toBe(false);
    expect(await active(there.session._id)).toBe(true);
  });

  it('can be used next to records from before', async () => {
    await SessionModel.collection.insertMany([{ user_email: 'a' }, { user_email: 'b' }]);
    await SessionModel.syncIndexes();
    await sessions.start(user);
    expect(await SessionModel.countDocuments()).toBe(3);
  });
});
