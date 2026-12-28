import {
  Controller,
  Get,
  Post,
  Patch,
  Delete,
  Param,
  Body,
  UseGuards,
  Req,
} from '@nestjs/common';
import { UsersService } from './user.service';
import { Roles, Permissions } from 'src/common/decorators'
import { UserRole } from 'src/common/enums/user-role.enum';
import { AuthGuard, RolesPermissionsGuard } from 'src/common/gaurds';
import { hashPassword } from 'src/common/passwords/passwords';
import { CreateUserDto } from './dto/create-user.dto';
import { UpdateUserDto } from './dto/update-user.dto';

@Controller('users')
export class UsersController {
  constructor(private readonly usersService: UsersService) {}

  // Protected route
  @UseGuards(AuthGuard, RolesPermissionsGuard)
  @Roles(UserRole.SUPER_ADMIN,UserRole.TENANT_ADMIN)
  @Permissions('tenant_admin')
  @Get('id')
  async getMe(@Req() req) {
    const { user_email, first_name, last_name, roles, tenant_id, preferences } = req.user;
    return { user_email, first_name, last_name, roles, tenant_id, preferences };
  }

  // Admin: Create new user
  @Post()
  async createUser(@Body() { password, ...user }: CreateUserDto) {
    return this.usersService.createUser({ ...user, password_hash: password && (await hashPassword(password)) });
  }

  // Admin: Get all users
  @Get()
  async getAllUsers() {
    return this.usersService.findAll();
  }

  // Admin: Get one user
  @Get(':user_email')
  async getUserByEmail(@Param('user_email') user_email: string) {
    return this.usersService.findOne({ user_email });
  }

  @Patch(':user_email')
  async updateUser(
    @Param('user_email') user_email: string,
    @Body() updateUserDto: UpdateUserDto,
  ) {
    return this.usersService.updateUserByEmail(user_email, updateUserDto);
  }

  // Admin: Soft delete user by email
  @Delete(':user_email')
  async deleteUser(@Param('user_email') user_email: string) {
    return this.usersService.deleteUserByEmail(user_email);
  }
}
