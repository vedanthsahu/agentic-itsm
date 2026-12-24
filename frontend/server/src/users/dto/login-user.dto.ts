import { IsEmail, IsNotEmpty, IsString } from 'class-validator';

export class LoginUserDto {
  @IsNotEmpty()
  loginId: string;

  @IsNotEmpty()
  password: string;
}
