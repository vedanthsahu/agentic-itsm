// Prints new secrets for .env. Usage: npm run --silent create-secrets
// Replacing LOGIN_PRIVATE_KEY later is safe: people stay logged in, because their session creates a new token.
import { generateKeyPairSync, randomBytes } from 'node:crypto';

const { privateKey } = generateKeyPairSync('ec', { namedCurve: 'P-256' });
console.log(`JWT_SECRET=${randomBytes(32).toString('hex')}`);
console.log(`LOGIN_PRIVATE_KEY=${privateKey.export({ type: 'pkcs8', format: 'der' }).toString('base64')}`);
