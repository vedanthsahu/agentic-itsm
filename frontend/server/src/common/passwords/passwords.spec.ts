import * as bcrypt from 'bcryptjs';
import { checkPassword, hashPassword } from './passwords';

describe('passwords', () => {
  it('are stored as Argon2id with 19 MiB, 2 passes and 1 thread', async () => {
    expect(await hashPassword('correct horse')).toMatch(/^\$argon2id\$v=19\$m=19456,t=2,p=1\$/);
  });

  it('are accepted only when they match', async () => {
    const stored = await hashPassword('correct horse');
    expect(await checkPassword('correct horse', stored)).toEqual({ ok: true, outdated: false });
    expect((await checkPassword('wrong horse', stored)).ok).toBe(false);
  });

  it('from before the change still work and are marked as outdated', async () => {
    const stored = await bcrypt.hash('old password', 4);
    expect(await checkPassword('old password', stored)).toEqual({ ok: true, outdated: true });
    expect((await checkPassword('wrong', stored)).ok).toBe(false);
  });

  it.each([undefined, null, '', 'not a hash'])('are refused when %p is stored', async (stored) => {
    expect((await checkPassword('anything', stored)).ok).toBe(false);
  });
});
