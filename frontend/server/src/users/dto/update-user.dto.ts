import { PartialType, PickType } from '@nestjs/mapped-types';
import { CreateUserDto } from './create-user.dto';

// E-mail address, user ID and tenant identify a user, so they cannot be changed here
export class UpdateUserDto extends PartialType(
  PickType(CreateUserDto, ['first_name', 'last_name', 'roles', 'is_active'] as const),
) {}
