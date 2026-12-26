import { checkSettings } from './settings';

const good = {
  MONGO_URI: 'mongodb://localhost:27017/agentic_itsm',
  JWT_SECRET: '6f1d0c2b9a7e4853b1c6d2e8f4a09b7c',
};

describe('checkSettings', () => {
  it('returns complete settings unchanged', () => {
    expect(checkSettings({ ...good })).toEqual(good);
  });

  it.each([undefined, '', '   ', 'supersecret', 'short', 'a'.repeat(64), 'replace-with-a-long-random-value-please'])(
    'refuses the login secret %p',
    (JWT_SECRET) => {
      expect(() => checkSettings({ ...good, JWT_SECRET })).toThrow('JWT_SECRET');
    },
  );

  it('names every problem at once', () => {
    expect(() => checkSettings({})).toThrow(/MONGO_URI[\s\S]*JWT_SECRET/);
  });

  it('never repeats the secret in the message', () => {
    expect(() => checkSettings({ ...good, JWT_SECRET: 'my-weak-one' })).not.toThrow('my-weak-one');
  });
});
