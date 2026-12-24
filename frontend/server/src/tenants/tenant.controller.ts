import { Body, Controller, Delete, Get, Param, Patch, Post, UseGuards, UseInterceptors } from '@nestjs/common';
import { TenantService } from './tenant.service';
import { CreateTenantDto } from './dto/create-tenant.dto';
import { TransformInterceptor } from '../common/interceptors/transform.interceptor';
import { TenantResponseDto } from './dto/tenant-response.dto';
import { UpdateTenantDto } from './dto/update-tenant.dto';
import { AuthGuard, RolesPermissionsGuard } from 'src/common/gaurds';
import { Roles } from 'src/common/decorators';
import { UserRole } from 'src/common/enums/user-role.enum';
import { Public } from 'src/common/decorators/public.decorator';

// @UseGuards(AuthGuard)
@Controller('tenants')
@UseInterceptors(new TransformInterceptor(TenantResponseDto))
export class TenantController {
  constructor(private readonly tenantService: TenantService) {}

  // Create Tenant
  @Roles(UserRole.SUPER_ADMIN)
  @Post()
  async create(@Body() createTenantDto: CreateTenantDto) {
    return this.tenantService.create(createTenantDto);
  }

  // Get tenant by tenant_id
  @Roles(UserRole.SUPER_ADMIN)
  @Get(':tenantId')
  async getTenant(@Param('tenantId') tenantId: string) {
    return this.tenantService.findByTenantId(tenantId);
  }

  // Get all tenants
  @Public()
  @Get()
  async getAllTenants() {
    return this.tenantService.findAll();
  }

  // Update Tenant
  @Roles(UserRole.SUPER_ADMIN)
  @Patch(':tenantId')
  async updateTenant(
    @Param('tenantId') tenantId: string,
    @Body() updateTenantDto: UpdateTenantDto,
  ) {
    console.log('UpdateTenantDto:', updateTenantDto);
    return this.tenantService.updateTenant(tenantId, updateTenantDto);
  }

  // Soft Delete Tenant
  @Roles(UserRole.SUPER_ADMIN)
  @Delete(':tenantId')
  async deleteTenant(@Param('tenantId') tenantId: string) {
    return this.tenantService.deleteTenant(tenantId);
  }

  // Hard Delete Tenant
  @Roles(UserRole.SUPER_ADMIN)
  @Delete(':tenantId/hard')
  async hardDeleteTenant(@Param('tenantId') tenantId: string) {
    return this.tenantService.hardDeleteTenant(tenantId);
  }
}
