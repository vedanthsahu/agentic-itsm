import { Logger, UnauthorizedException } from '@nestjs/common';
import { hashPassword } from '../common/passwords/passwords';
import { AuthService } from './auth.service';

// The rules that depend on the database are tested in login-security.mongo.spec.ts
describe('AuthService', () => {
  let user: any;
  const limits = { take: jest.fn(), clear: jest.fn(), giveBack: jest.fn() };
  const users = { findActive: jest.fn(async () => user), setResetCode: jest.fn(), useResetTry: jest.fn(), finishReset: jest.fn() };
  const mail = { sendResetOtp: jest.fn() };
  let log: jest.SpyInstance;
  let logError: jest.SpyInstance;

  const service = () =>
    new AuthService(
      users as any,
      {} as any,
      { start: async () => ({ session: { _id: 's1', user_id: 'u1' }, token: 'refresh' }) } as any,
      { describe: async () => ({ user_email: 'a@example.com' }) } as any,
      { create: () => 'access' } as any,
      mail as any,
      limits as any,
      {} as any,
    );
  const background = () => new Promise((done) => setTimeout(done, 20));

  beforeEach(async () => {
    process.env.JWT_SECRET = '6f1d0c2b9a7e4853b1c6d2e8f4a09b7c';
    user = { _id: 'u1', user_email: 'a@example.com', tenant_id: 't1', roles: ['user'], password_hash: await hashPassword('right') };
    jest.clearAllMocks();
    log = jest.spyOn(console, 'log').mockImplementation();
    logError = jest.spyOn(Logger.prototype, 'error').mockImplementation();
  });

  afterEach(() => {
    delete process.env.SMTP_USER;
    log.mockRestore();
    logError.mockRestore();
  });

  describe('login', () => {
    const failure = (loginId: string, password: string) =>
      service().login({ loginId, password }, '10.0.0.1').then(() => null, (error) => error);

    it('gives the same answer for an unknown account, a wrong password and an account without a password', async () => {
      const wrong = await failure('a@example.com', 'wrong');
      expect(wrong).toBeInstanceOf(UnauthorizedException);
      user.password_hash = undefined;
      expect((await failure('a@example.com', 'x')).getResponse()).toEqual(wrong.getResponse());
      user = null;
      expect((await failure('nobody@example.com', 'x')).getResponse()).toEqual(wrong.getResponse());
    });

    it('counts a try before it checks the password', async () => {
      limits.take.mockImplementation(async (key: string) => {
        if (key.startsWith('login-account')) throw new Error('too many');
      });
      expect((await failure('a@example.com', 'right')).message).toBe('too many');
      limits.take.mockReset();
    });

    it('counts the user ID and the e-mail address of one person together', async () => {
      await failure('ann', 'wrong');
      expect(limits.take).toHaveBeenCalledWith('login-account:a@example.com', 5);
      expect(limits.take).toHaveBeenCalledWith('login-address:10.0.0.1', 50);
      expect(limits.clear).not.toHaveBeenCalled();
    });

    it('starts the count again after a success', async () => {
      await service().login({ loginId: 'ann', password: 'right' }, '10.0.0.1');
      expect(limits.clear).toHaveBeenCalledWith('login-account:a@example.com');
      expect(limits.giveBack).toHaveBeenCalledWith('login-address:10.0.0.1');
    });
  });

  describe('forgotPassword', () => {
    const ask = () => service().forgotPassword({ user_email: 'a@example.com' }, '10.0.0.1');

    it('sends the code by e-mail, stores only a keyed hash and keeps the code out of the log', async () => {
      process.env.SMTP_USER = 'sender@example.com';
      await ask();
      await background();
      const [to, code] = mail.sendResetOtp.mock.calls[0];
      expect(to).toBe('a@example.com');
      expect(code).toMatch(/^\d{8}$/);
      const stored = users.setResetCode.mock.calls[0];
      expect(stored[0]).toBe('u1');
      expect(stored[1]).toMatch(/^[0-9a-f]{64}$/);
      expect(JSON.stringify(stored)).not.toContain(code);
      expect(log).not.toHaveBeenCalled();
    });

    it('prints the code when no mail account is set up, for local use', async () => {
      await ask();
      await background();
      expect(mail.sendResetOtp).not.toHaveBeenCalled();
      expect(log.mock.calls[0][0]).toMatch(/\d{8}/);
    });

    it('gives the same answer when the account is unknown or the mail cannot be sent', async () => {
      const known = await ask();
      process.env.SMTP_USER = 'sender@example.com';
      mail.sendResetOtp.mockRejectedValueOnce(new Error('mail server down'));
      expect(await ask()).toEqual(known);
      await background();
      expect(JSON.stringify(logError.mock.calls)).toContain('mail server down');
      user = null;
      users.setResetCode.mockClear();
      expect(await ask()).toEqual(known);
      await background();
      expect(users.setResetCode).not.toHaveBeenCalled();
    });

    it('limits how often codes can be requested', async () => {
      await ask();
      expect(limits.take).toHaveBeenCalledWith('reset-account:a@example.com', 5);
      expect(limits.take).toHaveBeenCalledWith('reset-address:10.0.0.1', 50);
    });
  });
});
