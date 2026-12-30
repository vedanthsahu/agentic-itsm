import { readPrivateKey } from '../../auth/login-tokens';

const MIN_SECRET_LENGTH = 32;
const HOW_TO_CREATE = 'Create it with: npm run --silent create-secrets';

function isWeakSecret(secret: string) {
  // Few different characters or an example text means it was typed, not generated
  return secret.length < MIN_SECRET_LENGTH || new Set(secret).size < 10 || /replace|change|example|your-/i.test(secret);
}

function isLoginKey(text: string) {
  try {
    return !!readPrivateKey(text);
  } catch {
    return false;
  }
}

/** Login cookies must not travel unencrypted, so http is only accepted on the same computer. */
function isSafeAppUrl(text: string) {
  try {
    const { protocol, hostname, origin } = new URL(text);
    return origin === text && (protocol === 'https:' || (protocol === 'http:' && ['localhost', '127.0.0.1'].includes(hostname)));
  } catch {
    return false;
  }
}

/** Stops the start-up when a required setting is missing or unsafe. */
export function checkSettings(env: Record<string, any>) {
  const problems: string[] = [];
  if (!env.MONGO_URI?.trim()) problems.push('MONGO_URI is missing.');
  if (isWeakSecret(env.JWT_SECRET?.trim() ?? '')) {
    problems.push(
      `JWT_SECRET must be a random value of at least ${MIN_SECRET_LENGTH} characters. ${HOW_TO_CREATE}`,
    );
  }
  if (!isLoginKey(env.LOGIN_PRIVATE_KEY?.trim() ?? '')) {
    problems.push(`LOGIN_PRIVATE_KEY is missing or not a P-256 key. ${HOW_TO_CREATE}`);
  }
  if (env.APP_URL && !isSafeAppUrl(env.APP_URL)) {
    problems.push('APP_URL must look like https://app.example.com, without a path. Only localhost may use http.');
  }
  if (env.TRUST_PROXY && !/^\d+$/.test(env.TRUST_PROXY)) {
    problems.push('TRUST_PROXY must be the number of proxies in front of this server, for example 1.');
  }
  if (env.ALLOW_SIGN_UP && !['true', 'false'].includes(env.ALLOW_SIGN_UP)) problems.push('ALLOW_SIGN_UP must be true or false.');
  if (problems.length) throw new Error(`Check the settings in .env:\n- ${problems.join('\n- ')}`);
  return env;
}
