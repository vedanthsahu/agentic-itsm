import { IsNotEmpty, IsString, Matches } from 'class-validator';

// Keys become field names in the database, where "$" at the start and "." have a special meaning
const KEY = /^(?!\$|__proto__$)[^.]+$/;
const KEY_MESSAGE = 'The category name must not start with "$" or contain "."';

export class AddCategoryDto {
  @IsString()
  @Matches(KEY, { message: KEY_MESSAGE })
  permission: string;

  @IsString()
  @IsNotEmpty()
  documentLabel: string;
}

export class EditCategoryDto {
  @IsString()
  @Matches(KEY, { message: KEY_MESSAGE })
  newKey: string;

  @IsString()
  @IsNotEmpty()
  newValue: string;
}
