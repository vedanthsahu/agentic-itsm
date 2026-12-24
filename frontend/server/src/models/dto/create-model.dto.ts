import { IsBoolean, IsNotEmpty, IsOptional, IsString } from 'class-validator';

export class CreateModelDto {
  @IsString()
  @IsNotEmpty()
  model_key: string;

  @IsString()
  @IsNotEmpty()
  model_name: string;

  @IsOptional()
  @IsString()
  model_version?: string;

  @IsString()
  provider: string;

  @IsOptional()
  @IsString()
  pricing?: string;

  @IsOptional()
  @IsBoolean()
  is_active?: boolean;

  @IsOptional()
  @IsBoolean()
  is_deleted?: boolean;

  @IsString()
  model_source: string;
}
