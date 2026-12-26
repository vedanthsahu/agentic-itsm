import { IsNotEmpty, IsString } from 'class-validator';

export class LoginUserDto {
  // User ID or e-mail address
  @IsString()
  @IsNotEmpty()
  loginId: string;

  @IsString()
  @IsNotEmpty()
  password: string;
}
