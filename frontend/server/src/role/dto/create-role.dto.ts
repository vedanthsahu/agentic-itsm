import { IsArray, IsBoolean, IsNotEmpty, IsOptional, IsString } from 'class-validator';

export class CreateRoleDto {
  @IsString()
  @IsNotEmpty()
  readonly role_name: string;

  @IsString()
  @IsNotEmpty()
  readonly tenant_id: string;

  @IsOptional()
  @IsString()
  readonly description?: string;

  @IsOptional()
  @IsArray()
  @IsString({ each: true })
  readonly permissions?: string[];

  @IsOptional()
  @IsBoolean()
  readonly is_system_role?: boolean;
}
