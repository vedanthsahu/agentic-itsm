import { execFileSync } from 'child_process';
import { createPublicKey } from 'crypto';
import * as jwt from 'jsonwebtoken';
import { join } from 'path';
import { LoginTokens } from '../../auth/login-tokens';
import { checkSettings } from './settings';

// What the script prints for a new .env file
const created = Object.fromEntries(
  execFileSync(process.execPath, [join(__dirname, '../../../scripts/create-secrets.mjs')], { encoding: 'utf8' })
    .trim()
    .split(/\r?\n/)
    .map((line) => [line.slice(0, line.indexOf('=')), line.slice(line.indexOf('=') + 1)]),
);

const good = {
  MONGO_URI: 'mongodb://localhost:27017/agentic_itsm',
  ...created,
};

describe('public-key.mjs', () => {
  it('prints the public half of the login key for the AI API', () => {
    const script = join(__dirname, '../../../scripts/public-key.mjs');
    const printed = execFileSync(process.execPath, [script], { encoding: 'utf8', env: { ...process.env, ...created } }).trim();
    expect(printed).toMatch(/^LOGIN_PUBLIC_KEY=/);
    const publicKey = createPublicKey({
      key: Buffer.from(printed.slice('LOGIN_PUBLIC_KEY='.length), 'base64'), format: 'der', type: 'spki',
    });
    expect(jwt.verify(new LoginTokens(created.LOGIN_PRIVATE_KEY).create('u1', 's1'), publicKey)).toMatchObject({ sid: 's1' });
  });
});

describe('checkSettings', () => {
  it('returns complete settings unchanged', () => {
    expect(checkSettings({ ...good })).toEqual(good);
  });

  it.each([undefined, '', '   ', 'supersecret', 'short', 'a'.repeat(64), 'replace-with-a-long-random-value-please'])(
    'refuses the secret %p',
    (JWT_SECRET) => {
      expect(() => checkSettings({ ...good, JWT_SECRET })).toThrow('JWT_SECRET');
    },
  );

  it.each(['yes', '-1', '1.5'])('refuses TRUST_PROXY=%s, which must be a number of proxies', (TRUST_PROXY) => {
    expect(() => checkSettings({ ...good, TRUST_PROXY })).toThrow('TRUST_PROXY');
  });

  it.each([undefined, '', '0', '2'])('accepts TRUST_PROXY=%s', (TRUST_PROXY) => {
    expect(() => checkSettings({ ...good, TRUST_PROXY })).not.toThrow();
  });

  it('refuses ALLOW_SIGN_UP=yes instead of quietly keeping it off', () => {
    expect(() => checkSettings({ ...good, ALLOW_SIGN_UP: 'yes' })).toThrow('ALLOW_SIGN_UP');
    expect(() => checkSettings({ ...good, ALLOW_SIGN_UP: 'true' })).not.toThrow();
  });

  it.each([undefined, '', 'abc', Buffer.from('not a key').toString('base64')])('refuses the login key %p', (LOGIN_PRIVATE_KEY) => {
    expect(() => checkSettings({ ...good, LOGIN_PRIVATE_KEY })).toThrow('LOGIN_PRIVATE_KEY');
  });

  it.each(['http://app.example.com', 'app.example.com', 'https://app.example.com/', 'https://app.example.com/itsm', 'ftp://localhost'])(
    'refuses APP_URL=%s',
    (APP_URL) => {
      expect(() => checkSettings({ ...good, APP_URL })).toThrow('APP_URL');
    },
  );

  it.each([undefined, '', 'https://app.example.com', 'http://localhost:4200', 'http://127.0.0.1:4200'])('accepts APP_URL=%s', (APP_URL) => {
    expect(() => checkSettings({ ...good, APP_URL })).not.toThrow();
  });

  it('names every problem at once', () => {
    expect(() => checkSettings({})).toThrow(/MONGO_URI[\s\S]*JWT_SECRET[\s\S]*LOGIN_PRIVATE_KEY/);
  });

  it('never repeats a secret in the message', () => {
    const settings = { ...good, JWT_SECRET: 'my-weak-one', LOGIN_PRIVATE_KEY: 'my-bad-key' };
    let message = '';
    try {
      checkSettings(settings);
    } catch (error) {
      message = error.message;
    }
    expect(message).toContain('LOGIN_PRIVATE_KEY');
    expect(message).not.toMatch(/my-weak-one|my-bad-key/);
  });
});
