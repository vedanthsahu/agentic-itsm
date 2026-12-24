import { PartialType } from '@nestjs/mapped-types';
import { CreateModelDto } from './create-model.dto';
import { IsBoolean, IsOptional, IsString } from 'class-validator';

export class UpdateModelDto extends PartialType(CreateModelDto) {
  @IsOptional()
  @IsString()
  model_name?: string;

  @IsOptional()
  @IsString()
  model_version?: string;

  @IsOptional()
  @IsString()
  provider?: string;

  @IsOptional()
  @IsString()
  pricing?: string;

  @IsOptional()
  @IsBoolean()
  is_active?: boolean;

  @IsOptional()
  @IsString()
  model_source?: string;
}
