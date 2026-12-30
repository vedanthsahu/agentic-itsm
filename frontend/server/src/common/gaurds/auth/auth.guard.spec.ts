import { UnauthorizedException } from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import { Public } from '../../access/access.decorators';
import { AuthGuard } from './auth.guard';

describe('AuthGuard', () => {
  const user = { user_email: 'a@example.com' };
  const loginCheck = { check: jest.fn(async (token?: string) => (token === 'good' ? user : null)) };
  const guard = new AuthGuard(new Reflector(), loginCheck as any);

  function check(headers: Record<string, string>, handler: any = () => null) {
    const request: any = { headers };
    const context: any = {
      getHandler: () => handler,
      getClass: () => AuthGuard,
      switchToHttp: () => ({ getRequest: () => request }),
    };
    return guard.canActivate(context).then((allowed) => ({ allowed, user: request.user }));
  }

  it('lets a logged-in person through and says who it is', async () => {
    expect(await check({ cookie: 'a=1; itsm_access=good; b=2' })).toEqual({ allowed: true, user });
  });

  it.each([
    ['nothing', {}],
    ['a wrong token', { cookie: 'itsm_access=bad' }],
    ['a cookie with a similar name', { cookie: 'xitsm_access=good' }],
    ['a header instead of the cookie', { authorization: 'Bearer good' }],
  ])('refuses %s', async (_name, headers) => {
    await expect(check(headers as any)).rejects.toThrow(UnauthorizedException);
  });

  it('leaves public pages open', async () => {
    const open = () => null;
    Public()({}, 'open', { value: open });
    expect(await check({}, open)).toEqual({ allowed: true, user: undefined });
  });
});
