import { createPrivateKey, createPublicKey, KeyObject } from 'crypto';
import * as jwt from 'jsonwebtoken';

const NAME = 'agentic-itsm';
export const ACCESS_MINUTES = 15;

/** Reads the key from LOGIN_PRIVATE_KEY: P-256, PKCS #8, base64 on one line. */
export function readPrivateKey(text: string): KeyObject {
  const key = createPrivateKey({ key: Buffer.from(text, 'base64'), format: 'der', type: 'pkcs8' });
  if (key.asymmetricKeyDetails?.namedCurve !== 'prime256v1') throw new Error('The key must use the curve P-256.');
  return key;
}

/**
 * Short-lived proof of a login. It only names the user and the session: roles are loaded for each request, so that a
 * change works at once. Other services can check it with the public key, but cannot create one.
 */
export class LoginTokens {
  private readonly privateKey: KeyObject;
  private readonly publicKey: KeyObject;

  constructor(key: string) {
    this.privateKey = readPrivateKey(key);
    this.publicKey = createPublicKey(this.privateKey);
  }

  create(userId: string, sessionId: string) {
    return jwt.sign({ sub: userId, sid: sessionId }, this.privateKey, {
      algorithm: 'ES256',
      issuer: NAME,
      audience: NAME,
      expiresIn: ACCESS_MINUTES * 60,
    });
  }

  read(token?: string): { userId: string; sessionId: string } | null {
    if (!token) return null;
    try {
      const { sub, sid } = jwt.verify(token, this.publicKey, {
        algorithms: ['ES256'],
        issuer: NAME,
        audience: NAME,
      }) as jwt.JwtPayload;
      return sub && sid ? { userId: sub, sessionId: sid } : null;
    } catch {
      return null;
    }
  }
}
