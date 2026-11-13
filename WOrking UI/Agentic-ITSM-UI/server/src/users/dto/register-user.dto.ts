import { IsEmail, IsNotEmpty, MinLength } from 'class-validator';

export class RegisterUserDto {

  @IsNotEmpty()
  first_name: string;

  @IsNotEmpty()
  last_name: string;

  @IsNotEmpty()
  user_id: string;

  @IsEmail()
  user_email: string;

  @MinLength(6)
  password: string;

  @IsNotEmpty()
  tenant_id: string;
}
