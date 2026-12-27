import { validateSync } from 'class-validator';
import { GoodPassword } from './password-rules';

class Form {
  user_email = 'annabelle.lee@example.com';
  @GoodPassword()
  password: any;
}

function problems(password: any) {
  const form = new Form();
  form.password = password;
  return validateSync(form).flatMap((error) => Object.values(error.constraints)).join();
}

describe('password rules', () => {
  it.each(['correct horse battery', 'k7Qw-zR2_vXp9LmT', 'mein hund mag käse', '839201847365', 'пароль моей кошки'])(
    'accept %p',
    (password) => expect(problems(password)).toBe(''),
  );

  it.each([undefined, 123456789012, { $ne: null }, '', 'k7Qw-zR2_vX'])('ask for 12 characters: %p', (password) =>
    expect(problems(password)).toContain('at least 12 characters'),
  );

  it.each([
    'aaaaaaaaaaaa', '123456789012', 'abcabcabcabc', 'password1234', 'Password2024!', 'P@ssw0rd1234', 'qwertyuiop12',
    'Welcome12345!', 'adminadmin123', 'letmein12345', 'iloveyou1234', 'passwordpassword', '1q2w3e4r5t6y', 'abcdefghijkl', 'sonyericsson', 'Unbelievable', 'q1w2e3r4t5y6',
  ])('refuse the common password %p', (password) => expect(problems(password)).toContain('easy to guess'));

  it('refuse the name in the e-mail address with a few digits', () =>
    expect(problems('Annabelle.lee12')).toContain('easy to guess'));
});
