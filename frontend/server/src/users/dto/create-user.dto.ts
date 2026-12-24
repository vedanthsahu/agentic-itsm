import { IsEmail, IsNotEmpty, MinLength, IsOptional, IsArray, IsBoolean } from 'class-validator';

export class CreateUserDto {
  @IsNotEmpty()
  first_name: string;

  @IsNotEmpty()
  last_name: string;

  @IsEmail()
  user_email: string;

  @MinLength(6)
  @IsOptional()
  password: string;

  @IsNotEmpty()
  tenant_id: string;

  @IsArray()
  @IsOptional()
  roles?: string[];

  @IsBoolean()
  @IsOptional()
  is_active?: boolean;

  @IsOptional()
  user_id?: string;
}
