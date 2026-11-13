import { IsBoolean, IsEmail, IsEnum, IsNotEmpty, IsNumber, IsOptional, IsString } from 'class-validator';

export class CreateTenantDto {

  @IsString()
  @IsNotEmpty()
  tenant_name: string;

  @IsString()
  @IsOptional()
  domain: string;

  @IsOptional()
  plan_type?: string;

  @IsOptional()
  max_tokens_per_month: number;

  @IsOptional()
  max_users: number;

  @IsOptional()
  billing_email: string;

  @IsOptional()
  @IsBoolean()
  is_active?: boolean;

  @IsOptional()
  theme?: string;

  @IsOptional()
  language?: string;

  @IsOptional()
  users?: string[];

  @IsOptional()
  models?: string;
}
