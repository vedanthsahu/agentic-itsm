import { registerDecorator, ValidationArguments } from 'class-validator';
import { isCommonPassword } from './common-passwords';

const MIN_LENGTH = 12;
const TOO_SHORT = `Use at least ${MIN_LENGTH} characters for the password`;
const TOO_COMMON = 'This password is easy to guess. Try several words that do not belong together';

const COMMON_WORDS = [
  'password', 'passwort', 'passw', 'welcome', 'admin', 'administrator', 'letmein', 'iloveyou', 'login', 'changeme', 'secret',
  'master', 'monkey', 'dragon', 'football', 'baseball', 'princess', 'sunshine', 'superman', 'batman', 'whatever', 'default',
  'test', 'user', 'guest', 'root', 'qwerty', 'qwertz', 'azerty',
];
// The alphabet, digits and keyboard rows, also backwards
const ROWS = [
  'abcdefghijklmnopqrstuvwxyz', '01234567890', 'qwertyuiop', 'asdfghjkl', 'zxcvbnm', '1q2w3e4r5t6y7u8i9o0p',
  '1qaz2wsx3edc4rfv5tgb',
];
const SEQUENCES = ROWS.flatMap((row) => [row, [...row].reverse().join('')]);
const LOOKALIKES = { '@': 'a', $: 's', '0': 'o', '3': 'e' };

/** Takes out known words and sequences. If hardly anything is left, the password is easy to guess. */
function isEasyToGuess(password: string, email: unknown) {
  const text = password.toLowerCase();
  const plain = text.replace(/[@$03]/g, (character) => LOOKALIKES[character]);
  const name = typeof email === 'string' ? email.split('@')[0].toLowerCase() : '';
  const words = [...COMMON_WORDS, name, ...name.split(/[^\p{L}]+/u)].filter((word) => word.length > 2);
  return [text, plain].some((version) => new Set(withoutSequences(withoutWords(version, words))).size < 5);
}

function withoutWords(text: string, words: string[]) {
  const longestFirst = [...words].sort((a, b) => b.length - a.length);
  return longestFirst.reduce((rest, word) => rest.split(word).join(''), text);
}

function withoutSequences(text: string) {
  let rest = '';
  for (let start = 0; start < text.length; ) {
    let end = start + 1;
    while (end < text.length && SEQUENCES.some((row) => row.includes(text.slice(start, end + 1)))) end++;
    if (end - start < 3) rest += text.slice(start, end);
    start = end;
  }
  return rest;
}

function problemWith(password: unknown, form: any): string | undefined {
  if (typeof password !== 'string' || password.length < MIN_LENGTH) return TOO_SHORT;
  if (isCommonPassword(password) || isEasyToGuess(password, form.user_email)) return TOO_COMMON;
}

/** For passwords that somebody chooses now. A login must accept older ones too. */
export function GoodPassword() {
  return (form: object, propertyName: string) =>
    registerDecorator({
      name: 'goodPassword',
      target: form.constructor,
      propertyName,
      validator: {
        validate: (value: unknown, { object }: ValidationArguments) => !problemWith(value, object),
        defaultMessage: ({ value, object }: ValidationArguments) => problemWith(value, object),
      },
    });
}
