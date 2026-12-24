import { UnauthorizedException } from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import * as jwt from 'jsonwebtoken';
import { AuthGuard } from './auth.guard';

describe('AuthGuard', () => {
  function check(authorization?: string) {
    process.env.JWT_SECRET = 'right-secret';
    const request: any = { headers: { authorization } };
    const context: any = {
      getHandler: () => check,
      getClass: () => AuthGuard,
      switchToHttp: () => ({ getRequest: () => request }),
    };
    return { allowed: new AuthGuard(new Reflector()).canActivate(context), request };
  }

  afterEach(() => delete process.env.JWT_SECRET);

  it('accepts a token signed with our secret', () => {
    const { allowed, request } = check(`Bearer ${jwt.sign({ user_email: 'a@example.com' }, 'right-secret')}`);
    expect(allowed).toBe(true);
    expect(request.user.user_email).toBe('a@example.com');
  });

  it('rejects a missing token and one signed with another secret', () => {
    expect(() => check()).toThrow(UnauthorizedException);
    expect(() => check(`Bearer ${jwt.sign({}, 'wrong-secret')}`)).toThrow(UnauthorizedException);
  });
});
