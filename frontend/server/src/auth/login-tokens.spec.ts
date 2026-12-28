import { generateKeyPairSync } from 'crypto';
import * as jwt from 'jsonwebtoken';
import { LoginTokens, readPrivateKey } from './login-tokens';

const newKey = (namedCurve = 'P-256') =>
  generateKeyPairSync('ec', { namedCurve }).privateKey.export({ type: 'pkcs8', format: 'der' }).toString('base64');

describe('LoginTokens', () => {
  const key = newKey();
  const tokens = new LoginTokens(key);
  const claims = { sub: 'u1', sid: 's1' };
  const options = { algorithm: 'ES256', issuer: 'agentic-itsm', audience: 'agentic-itsm', expiresIn: 60 } as const;

  it('reads its own tokens, which are valid for 15 minutes and hold no personal data', () => {
    const token = tokens.create('u1', 's1');
    expect(tokens.read(token)).toEqual({ userId: 'u1', sessionId: 's1' });
    const { iat, exp, ...rest } = jwt.decode(token) as any;
    expect(exp - iat).toBe(15 * 60);
    expect(rest).toEqual({ ...claims, iss: 'agentic-itsm', aud: 'agentic-itsm' });
  });

  it.each([
    ['nothing', undefined],
    ['text that is no token', 'abc'],
    ['another key', new LoginTokens(newKey()).create('u1', 's1')],
    ['an expired token', jwt.sign(claims, readPrivateKey(key), { ...options, expiresIn: -1 })],
    ['another issuer', jwt.sign(claims, readPrivateKey(key), { ...options, issuer: 'other' })],
    ['another audience', jwt.sign(claims, readPrivateKey(key), { ...options, audience: 'other' })],
    ['a token without a session', jwt.sign({ sub: 'u1' }, readPrivateKey(key), options)],
    ['a token without a signature', jwt.sign(claims, null, { ...options, algorithm: 'none' })],
    ['a token signed with a password', jwt.sign(claims, 'secret', { ...options, algorithm: 'HS256' })],
  ])('refuses %s', (_name, token) => {
    expect(tokens.read(token)).toBeNull();
  });

  it('accepts only P-256 keys', () => {
    expect(() => readPrivateKey(newKey('P-384'))).toThrow();
    expect(() => readPrivateKey('not a key')).toThrow();
  });
});
