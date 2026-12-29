// Prints the public half of LOGIN_PRIVATE_KEY for backend/.env. Usage: npm run --silent public-key
// With it, the AI API can check a login but not create one.
import { createPrivateKey, createPublicKey } from 'node:crypto';
import dotenv from 'dotenv';

dotenv.config({ quiet: true });
const key = process.env.LOGIN_PRIVATE_KEY;
if (!key) {
  console.error('LOGIN_PRIVATE_KEY is missing in .env. Create it with: npm run --silent create-secrets');
  process.exit(1);
}
const privateKey = createPrivateKey({ key: Buffer.from(key, 'base64'), format: 'der', type: 'pkcs8' });
console.log(`LOGIN_PUBLIC_KEY=${createPublicKey(privateKey).export({ type: 'spki', format: 'der' }).toString('base64')}`);
