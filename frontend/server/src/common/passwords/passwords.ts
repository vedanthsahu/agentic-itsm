import * as argon2 from 'argon2';
import * as bcrypt from 'bcryptjs';
import { randomBytes } from 'crypto';

const ARGON2ID: argon2.HashOptions = { type: argon2.argon2id, memoryCost: 19456, timeCost: 2, parallelism: 1 };

export function hashPassword(password: string): Promise<string> {
  return argon2.hash(password, ARGON2ID);
}

let unusableHash: Promise<string>;

/**
 * Checks a password against the stored hash. `outdated` means that the hash should be replaced, for example because it
 * still uses bcrypt. Without a usable hash it does the same work, so the time does not show whether an account exists.
 */
export async function checkPassword(password: string, stored?: string | null) {
  if (/^\$2[aby]\$/.test(stored ?? '')) {
    return { ok: await bcrypt.compare(password, stored), outdated: true };
  }
  if (!stored?.startsWith('$argon2')) {
    unusableHash ??= hashPassword(randomBytes(32).toString('hex'));
    await argon2.verify(await unusableHash, password);
    return { ok: false, outdated: false };
  }
  return { ok: await argon2.verify(stored, password), outdated: argon2.needsRehash(stored, ARGON2ID) };
}
