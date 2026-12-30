import { Body, Controller, Delete, Get, Param, Patch, Post } from '@nestjs/common';
import type { LoggedInUser } from 'src/auth/login-check.service';
import { CurrentUser, TenantAdmin } from 'src/common/access';
import { UserAdminService } from './user-admin.service';
import { CreateUserDto } from './dto/create-user.dto';
import { UpdateUserDto } from './dto/update-user.dto';

/** For admins. People change their own name at /auth/profile. */
@Controller('users')
export class UsersController {
  constructor(private readonly users: UserAdminService) {}

  @TenantAdmin()
  @Post()
  create(@CurrentUser() admin: LoggedInUser, @Body() user: CreateUserDto) {
    return this.users.create(admin, user);
  }

  @TenantAdmin()
  @Get()
  list(@CurrentUser() admin: LoggedInUser) {
    return this.users.list(admin);
  }

  @TenantAdmin()
  @Get(':user_email')
  get(@CurrentUser() admin: LoggedInUser, @Param('user_email') user_email: string) {
    return this.users.get(admin, user_email);
  }

  @TenantAdmin()
  @Patch(':user_email')
  update(@CurrentUser() admin: LoggedInUser, @Param('user_email') user_email: string, @Body() changes: UpdateUserDto) {
    return this.users.update(admin, user_email, changes);
  }

  // Soft delete
  @TenantAdmin()
  @Delete(':user_email')
  remove(@CurrentUser() admin: LoggedInUser, @Param('user_email') user_email: string) {
    return this.users.remove(admin, user_email);
  }
}
