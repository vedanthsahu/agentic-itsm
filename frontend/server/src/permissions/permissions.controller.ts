import { Body, Controller, Delete, Get, Param, Patch, Post, Query } from '@nestjs/common';
import type { LoggedInUser } from 'src/auth/login-check.service';
import { CurrentUser, TenantAdmin, tenantFor } from 'src/common/access';
import { TenantQueryDto } from 'src/common/access/tenant-query.dto';
import { PermissionsService } from './permissions.service';
import { CreatePermissionDto } from './dto/create-permission.dto';
import { UpdatePermissionDto } from './dto/update-permission.dto';

/** The list of permissions a tenant can choose from. What a person may do depends on their roles, not on this list. */
@Controller('permissions')
export class PermissionsController {
  constructor(private readonly permissionsService: PermissionsService) {}

  @TenantAdmin()
  @Post()
  async createPermission(@CurrentUser() admin: LoggedInUser, @Body() permission: CreatePermissionDto) {
    return this.permissionsService.createPermission({ ...permission, tenant_id: tenantFor(admin, permission.tenant_id) });
  }

  @TenantAdmin()
  @Get()
  async getAllPermission(@CurrentUser() admin: LoggedInUser, @Query() { tenant_id }: TenantQueryDto) {
    return this.permissionsService.findAllPermissions(tenantFor(admin, tenant_id));
  }

  @TenantAdmin()
  @Get(':permission_id')
  async getPermission(
    @CurrentUser() admin: LoggedInUser,
    @Param('permission_id') id: string,
    @Query() { tenant_id }: TenantQueryDto,
  ) {
    return this.permissionsService.findPermissionById(id, tenantFor(admin, tenant_id));
  }

  @TenantAdmin()
  @Patch(':permission_id')
  async updatePermission(
    @CurrentUser() admin: LoggedInUser,
    @Param('permission_id') id: string,
    @Query() { tenant_id }: TenantQueryDto,
    @Body() changes: UpdatePermissionDto,
  ) {
    return this.permissionsService.updatePermissionById(id, tenantFor(admin, tenant_id), changes);
  }

  @TenantAdmin()
  @Delete(':id')
  async deletePermission(@CurrentUser() admin: LoggedInUser, @Param('id') id: string, @Query() { tenant_id }: TenantQueryDto) {
    return this.permissionsService.deletePermission(id, tenantFor(admin, tenant_id));
  }

  @TenantAdmin()
  @Delete(':id/hard')
  async hardDeletePermission(@CurrentUser() admin: LoggedInUser, @Param('id') id: string, @Query() { tenant_id }: TenantQueryDto) {
    return this.permissionsService.hardDeletePermission(id, tenantFor(admin, tenant_id));
  }
}
