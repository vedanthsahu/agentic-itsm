import { Body, Controller, Delete, Get, Param, Patch, Post, UseInterceptors } from '@nestjs/common';
import { TenantService } from './tenant.service';
import { CreateTenantDto } from './dto/create-tenant.dto';
import { TransformInterceptor } from '../common/interceptors/transform.interceptor';
import { TenantResponseDto } from './dto/tenant-response.dto';
import { UpdateTenantDto } from './dto/update-tenant.dto';
import type { LoggedInUser } from 'src/auth/login-check.service';
import { CurrentUser, isSuperAdmin, SuperAdmin, TenantAdmin, tenantFor } from 'src/common/access';

@Controller('tenants')
@UseInterceptors(new TransformInterceptor(TenantResponseDto))
export class TenantController {
  constructor(private readonly tenantService: TenantService) {}

  // Create Tenant
  @SuperAdmin()
  @Post()
  async create(@Body() createTenantDto: CreateTenantDto) {
    return this.tenantService.create(createTenantDto);
  }

  // Get tenant by tenant_id
  @TenantAdmin()
  @Get(':tenantId')
  async getTenant(@CurrentUser() admin: LoggedInUser, @Param('tenantId') tenantId: string) {
    return this.tenantService.findByTenantId(tenantFor(admin, tenantId));
  }

  // Get all tenants. An admin of one tenant only sees that one.
  @TenantAdmin()
  @Get()
  async getAllTenants(@CurrentUser() admin: LoggedInUser) {
    return isSuperAdmin(admin) ? this.tenantService.findAll() : [await this.tenantService.findByTenantId(admin.tenant_id)];
  }

  // Update Tenant
  @SuperAdmin()
  @Patch(':tenantId')
  async updateTenant(
    @Param('tenantId') tenantId: string,
    @Body() updateTenantDto: UpdateTenantDto,
  ) {
    return this.tenantService.updateTenant(tenantId, updateTenantDto);
  }

  // Soft Delete Tenant
  @SuperAdmin()
  @Delete(':tenantId')
  async deleteTenant(@Param('tenantId') tenantId: string) {
    return this.tenantService.deleteTenant(tenantId);
  }

  // Hard Delete Tenant
  @SuperAdmin()
  @Delete(':tenantId/hard')
  async hardDeleteTenant(@Param('tenantId') tenantId: string) {
    return this.tenantService.hardDeleteTenant(tenantId);
  }
}
