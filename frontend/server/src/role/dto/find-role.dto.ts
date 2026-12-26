import { IsNotEmpty, IsString } from 'class-validator';

export class FindRoleDto {
  @IsString()
  @IsNotEmpty()
  role: string;

  @IsString()
  @IsNotEmpty()
  tenant_id: string;
}
