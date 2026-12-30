import { IsNotEmpty, IsOptional, IsString } from 'class-validator';

export class TenantQueryDto {
  @IsOptional()
  @IsString()
  @IsNotEmpty()
  tenant_id?: string;
}
