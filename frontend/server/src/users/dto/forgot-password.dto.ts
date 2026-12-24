import { IsEmail } from 'class-validator';

export class ForgotPasswordDto {
  @IsEmail()
  user_email: string;
}
