import { IsEmail, IsNotEmpty, MinLength } from 'class-validator';

export class ResetPasswordDto {
  @IsEmail()
  user_email: string;

  @IsNotEmpty()
  otp: string;

  @MinLength(6)
  password: string;
}
