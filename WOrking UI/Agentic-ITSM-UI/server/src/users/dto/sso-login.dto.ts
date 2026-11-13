import { IsNotEmpty } from 'class-validator';

export class SsoLoginDto {
  @IsNotEmpty()
  token: string;

}
