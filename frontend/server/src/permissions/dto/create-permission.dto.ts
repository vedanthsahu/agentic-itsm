import { IsNotEmpty, IsOptional, IsString } from 'class-validator';

export class CreatePermissionDto {
  // Made from the name when left out. Document categories set it to match the category key.
  @IsOptional()
  @IsString()
  @IsNotEmpty()
  readonly permission_id?: string;

  @IsString()
  @IsNotEmpty()
  readonly permission_name: string;

  @IsString()
  @IsNotEmpty()
  readonly tenant_id: string;

  @IsOptional()
  @IsString()
  readonly description?: string;

  @IsOptional()
  @IsString()
  readonly type?: string;
}
