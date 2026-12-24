import {
  ConflictException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { InjectModel } from '@nestjs/mongoose';
import { Model } from 'mongoose';
import { Tenant, TenantDocument } from './schemas/tenant.schema';
import { CreateTenantDto } from './dto/create-tenant.dto';
import { UpdateTenantDto } from './dto/update-tenant.dto';

@Injectable()
export class TenantService {
  constructor(
    @InjectModel(Tenant.name) private tenantModel: Model<TenantDocument>,
  ) {}

  // Create new tenant
  async create(createTenantDto: CreateTenantDto): Promise<Tenant> {
    const baseTenantId = createTenantDto.tenant_name
      .trim() // remove leading/trailing spaces
      .toLowerCase() 
      .replace(/[\s-]+/g, '_') // replace spaces or hyphens with underscores
      .replace(/[^a-z0-9_]/g, ''); // remove special characters

    // Step 2: Ensure uniqueness by checking if it already exists
    let uniqueTenantId = baseTenantId;
    let counter = 1;
    while (await this.tenantModel.findOne({ tenant_id: uniqueTenantId })) {
      uniqueTenantId = `${baseTenantId}_${counter++}`;
    }

    // Step 3: Create the tenant document
    const tenant = new this.tenantModel({
      ...createTenantDto,
      tenant_id: uniqueTenantId,
      billing_info: {
        billing_email: createTenantDto.billing_email,
      },
      preferences: {
        theme: createTenantDto.theme || 'dark',
        language: createTenantDto.language || 'en',
      },
    });

    // Step 4: Save and return
    return tenant.save();
  }

  // Get tenant by tenant_id
  async findByTenantId(tenantId: string): Promise<Tenant> {
    const tenant = await this.tenantModel.findOne({
      tenant_id: tenantId,
      is_deleted: false,
    });
    if (!tenant) {
      throw new NotFoundException('Tenant not found');
    }
    return tenant;
  }

  // Get all tenants
  async findAll(): Promise<Tenant[]> {
    return this.tenantModel.find({ is_deleted: false }).exec();
  }

  // Add a user to a tenant
  async addTenantUser(tenantId: string, userEmail: string): Promise<Tenant> {
    const updatedTenant = await this.tenantModel.findOneAndUpdate(
      { tenant_id: tenantId, is_deleted: false },
      { $addToSet: { users: userEmail } }, // $addToSet ensures no duplicates
      { new: true }, // return the updated document
    );

    if (!updatedTenant) {
      throw new NotFoundException('Tenant not found');
    }

    return updatedTenant;
  }

  // update tenant by tenant ID
  async updateTenant(
    tenantId: string,
    updateTenantDto: UpdateTenantDto,
  ): Promise<Tenant> {
    const tenant = await this.tenantModel.findOne({
      tenant_id: tenantId,
      is_deleted: false,
    });
    if (!tenant) {
      throw new NotFoundException('Tenant not found');
    }

    // Update billing_info if provided
    if (updateTenantDto.billing_email) {
      tenant.billing_info = {
        billing_email:
          updateTenantDto.billing_email || tenant.billing_info.billing_email,
      };
    }

    // Update preferences if provided
    if (updateTenantDto.theme || updateTenantDto.language) {
      tenant.preferences = {
        theme: updateTenantDto.theme || tenant.preferences.theme,
        language: updateTenantDto.language || tenant.preferences.language,
      };
    }

    // Update other simple fields
    Object.assign(tenant, {
      tenant_name: updateTenantDto.tenant_name ?? tenant.tenant_name,
      domain: updateTenantDto.domain ?? tenant.domain,
      plan_type: updateTenantDto.plan_type ?? tenant.plan_type,
      max_tokens_per_month:
        updateTenantDto.max_tokens_per_month ?? tenant.max_tokens_per_month,
      max_users: updateTenantDto.max_users ?? tenant.max_users,
      is_active: updateTenantDto.is_active ?? tenant.is_active,
      users: updateTenantDto.users ?? tenant.users,
      models: updateTenantDto.models ?? tenant.models,
    });

    return tenant.save();
  }

  // Soft delete tenant
  async deleteTenant(tenantId: string): Promise<{ message: string }> {
    const result = await this.tenantModel.findOneAndUpdate(
      { tenant_id: tenantId, is_deleted: false },
      { is_deleted: true },
      { new: true },
    );

    if (!result) {
      throw new NotFoundException('Tenant not found or already deleted');
    }

    return { message: 'Tenant deleted successfully' };
  }

  // Hard Delete tenant
  async hardDeleteTenant(tenantId: string): Promise<{ message: string }> {
    const result = await this.tenantModel.findOneAndDelete({
      tenant_id: tenantId,
    });

    if (!result) {
      throw new NotFoundException('Tenant not found or already deleted');
    }

    return { message: 'Tenant permanently deleted from database' };
  }
}
