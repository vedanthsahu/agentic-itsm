import { IsEmail, isNotEmpty, IsNotEmpty, IsString, MinLength } from 'class-validator';

export class GetCategoriesDto {
  @IsString()
  tenantId: string;
}
