import { IsEmail, IsNotEmpty, IsString } from 'class-validator';
import { GoodPassword } from 'src/common/passwords/password-rules';

export class ResetPasswordDto {
  @IsEmail()
  user_email: string;

  @IsString()
  @IsNotEmpty()
  otp: string;

  @GoodPassword()
  password: string;
}
