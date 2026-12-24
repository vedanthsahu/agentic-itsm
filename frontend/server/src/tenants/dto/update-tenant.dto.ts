import { IsBoolean, IsEmail, IsEnum, IsOptional, IsString, IsNumber } from 'class-validator';

export class UpdateTenantDto {
  @IsOptional()
  @IsString()
  tenant_name?: string;

  @IsOptional()
  @IsString()
  domain?: string;

  @IsOptional()
  @IsEnum(['basic', 'standard', 'enterprise'])
  plan_type?: string;

  @IsOptional()
  @IsNumber()
  max_tokens_per_month?: number;

  @IsOptional()
  @IsNumber()
  max_users?: number;

  @IsOptional()
  @IsEmail()
  billing_email?: string;

  @IsOptional()
  @IsBoolean()
  is_active?: boolean;

  @IsOptional()
  @IsString()
  theme?: string;

  @IsOptional()
  @IsString()
  language?: string;

  @IsOptional()
  users?: string[];

  @IsOptional()
  models?: string;
}
