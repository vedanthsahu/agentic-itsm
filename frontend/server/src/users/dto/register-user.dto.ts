import { IsEmail, IsNotEmpty, IsString } from 'class-validator';
import { GoodPassword } from 'src/common/passwords/password-rules';

export class RegisterUserDto {
  @IsString()
  @IsNotEmpty()
  first_name: string;

  @IsString()
  @IsNotEmpty()
  last_name: string;

  @IsString()
  @IsNotEmpty()
  user_id: string;

  @IsEmail()
  user_email: string;

  @GoodPassword()
  password: string;

  @IsString()
  @IsNotEmpty()
  tenant_id: string;
}
