import {
  IsArray, IsBoolean, IsEmail, IsIn, IsNotEmpty, IsNumber, IsOptional, IsString,
} from 'class-validator';

export class CreateTenantDto {
  @IsString()
  @IsNotEmpty()
  tenant_name: string;

  @IsOptional()
  @IsString()
  domain?: string;

  @IsOptional()
  @IsIn(['basic', 'standard', 'enterprise'])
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
  @IsArray()
  @IsString({ each: true })
  users?: string[];

  @IsOptional()
  @IsString()
  models?: string;
}
