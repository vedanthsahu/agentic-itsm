import { Body, Controller, Delete, Get, Param, Patch, Post, Query } from '@nestjs/common';
import type { LoggedInUser } from 'src/auth/login-check.service';
import { checkMayHandle, CurrentUser, TenantAdmin, tenantFor } from 'src/common/access';
import { TenantQueryDto } from 'src/common/access/tenant-query.dto';
import { RoleService } from './role.service';
import { CreateRoleDto } from './dto/create-role.dto';
import { FindRoleDto } from './dto/find-role.dto';
import { UpdateRoleDto } from './dto/update-role.dto';

/** Every tenant has its own roles, often with the same names. Super admins choose the tenant with ?tenant_id= */
@Controller('role')
export class RoleController {
  constructor(private roleService: RoleService) {}

  @TenantAdmin()
  @Get('all')
  async getAllRoles(@CurrentUser() admin: LoggedInUser, @Query() { tenant_id }: TenantQueryDto) {
    return this.roleService.findAll(tenantFor(admin, tenant_id));
  }

  @TenantAdmin()
  @Get()
  async getRole(@CurrentUser() admin: LoggedInUser, @Query() { role, tenant_id }: FindRoleDto) {
    return this.roleService.findOneByIdAndTenant(role, tenantFor(admin, tenant_id));
  }

  @TenantAdmin()
  @Post()
  async createRole(@CurrentUser() admin: LoggedInUser, @Body() role: CreateRoleDto) {
    const tenant_id = tenantFor(admin, role.tenant_id);
    checkMayHandle(admin, role.permissions);
    return this.roleService.create({ ...role, tenant_id });
  }

  @TenantAdmin()
  @Patch(':id')
  async updateRole(
    @CurrentUser() admin: LoggedInUser,
    @Param('id') id: string,
    @Query() { tenant_id }: TenantQueryDto,
    @Body() changes: UpdateRoleDto,
  ) {
    const role = await this.roleService.findOneByIdAndTenant(id, tenantFor(admin, tenant_id));
    checkMayHandle(admin, role.permissions);
    checkMayHandle(admin, changes.permissions);
    return this.roleService.update(id, role.tenant_id, changes);
  }

  @TenantAdmin()
  @Delete(':id')
  async deleteRole(@CurrentUser() admin: LoggedInUser, @Param('id') id: string, @Query() { tenant_id }: TenantQueryDto) {
    const role = await this.roleService.findOneByIdAndTenant(id, tenantFor(admin, tenant_id));
    checkMayHandle(admin, role.permissions);
    return this.roleService.remove(id, role.tenant_id);
  }
}
