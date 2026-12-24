import { AuthService } from './auth.service';

describe('AuthService.forgotPassword', () => {
  const user: any = { user_email: 'a@example.com', save: jest.fn() };
  const sendResetOtp = jest.fn();
  let log: jest.SpyInstance;

  function service() {
    return new AuthService(
      { findOne: async () => user } as any,
      {} as any,
      {} as any,
      {} as any,
      { get: () => undefined } as any,
      { sendResetOtp } as any,
    );
  }

  beforeEach(() => {
    sendResetOtp.mockReset();
    log = jest.spyOn(console, 'log').mockImplementation();
  });

  afterEach(() => {
    delete process.env.SMTP_USER;
    log.mockRestore();
  });

  it('sends the code by e-mail and keeps it out of the log', async () => {
    process.env.SMTP_USER = 'sender@example.com';
    await service().forgotPassword({ user_email: 'a@example.com' });
    expect(user.reset_password_otp).toMatch(/^\d{6}$/);
    expect(sendResetOtp).toHaveBeenCalledWith('a@example.com', user.reset_password_otp);
    expect(log).not.toHaveBeenCalled();
  });

  it('prints the code when no mail account is set up, for local use', async () => {
    await service().forgotPassword({ user_email: 'a@example.com' });
    expect(sendResetOtp).not.toHaveBeenCalled();
    expect(log.mock.calls[0][0]).toContain(user.reset_password_otp);
  });
});
