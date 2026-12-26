const MIN_SECRET_LENGTH = 32;

function isWeakSecret(secret: string) {
  // Few different characters or an example text means it was typed, not generated
  return secret.length < MIN_SECRET_LENGTH || new Set(secret).size < 10 || /replace|change|example|your-/i.test(secret);
}

/** Stops the start-up when a required setting is missing or unsafe. */
export function checkSettings(env: Record<string, any>) {
  const problems: string[] = [];
  if (!env.MONGO_URI?.trim()) problems.push('MONGO_URI is missing.');
  if (isWeakSecret(env.JWT_SECRET?.trim() ?? '')) {
    problems.push(
      `JWT_SECRET must be a random value of at least ${MIN_SECRET_LENGTH} characters. Create one with: ` +
        `node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"`,
    );
  }
  if (problems.length) throw new Error(`Check the settings in .env:\n- ${problems.join('\n- ')}`);
  return env;
}
