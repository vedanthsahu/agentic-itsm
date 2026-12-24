import { IsNotEmpty, IsString, IsObject } from 'class-validator';

export class CreateCategoryDto {
  @IsNotEmpty()
  @IsString()
  tenantId: string;

  @IsObject()
  categories: Record<string, string>;
}
