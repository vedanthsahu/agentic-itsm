import { Injectable, NotFoundException } from '@nestjs/common';
import type { LoggedInUser } from 'src/auth/login-check.service';
import { checkMayHandle, isSuperAdmin, tenantFor } from 'src/common/access';
import { hashPassword } from 'src/common/passwords/passwords';
import { RoleService } from 'src/role/role.service';
import { CreateUserDto } from './dto/create-user.dto';
import { UpdateUserDto } from './dto/update-user.dto';
import { UsersService } from './user.service';

/** What admins may do with the people of their tenant. Super admins may do it in all tenants. */
@Injectable()
export class UserAdminService {
  constructor(
    private readonly users: UsersService,
    private readonly roles: RoleService,
  ) {}

  list(admin: LoggedInUser) {
    return this.users.findAll(isSuperAdmin(admin) ? undefined : admin.tenant_id);
  }

  async get(admin: LoggedInUser, user_email: string) {
    const tenant = isSuperAdmin(admin) ? {} : { tenant_id: admin.tenant_id };
    const user = await this.users.findOne({ user_email, is_deleted: false, ...tenant });
    if (!user) throw new NotFoundException(`User with email ${user_email} not found`);
    return user;
  }

  async create(admin: LoggedInUser, { password, ...user }: CreateUserDto) {
    const tenant_id = tenantFor(admin, user.tenant_id);
    if (user.roles) await this.roles.checkMayGive(admin, user.roles, tenant_id);
    return this.users.createUser({ ...user, tenant_id, password_hash: password && (await hashPassword(password)) });
  }

  async update(admin: LoggedInUser, user_email: string, changes: UpdateUserDto) {
    const { tenant_id } = await this.getChangeable(admin, user_email);
    if (changes.roles) await this.roles.checkMayGive(admin, changes.roles, tenant_id);
    return this.users.updateUserByEmail(user_email, changes);
  }

  async remove(admin: LoggedInUser, user_email: string) {
    await this.getChangeable(admin, user_email);
    return this.users.deleteUserByEmail(user_email);
  }

  /** A super admin can only be changed by a super admin. */
  private async getChangeable(admin: LoggedInUser, user_email: string) {
    const user = await this.get(admin, user_email);
    checkMayHandle(admin, await this.roles.permissionsOf(user.roles, user.tenant_id));
    return user;
  }
}
