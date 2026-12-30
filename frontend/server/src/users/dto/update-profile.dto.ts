import { PartialType, PickType } from '@nestjs/mapped-types';
import { CreateUserDto } from './create-user.dto';

/** What people may change about themselves. */
export class UpdateProfileDto extends PartialType(PickType(CreateUserDto, ['first_name', 'last_name'] as const)) {}
