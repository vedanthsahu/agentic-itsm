import { Injectable, NotFoundException } from '@nestjs/common';
import { CreatePermissionDto } from './dto/create-permission.dto';
import { UpdatePermissionDto } from './dto/update-permission.dto';
import { InjectModel } from '@nestjs/mongoose';
import { Permission } from './schemas/permission.schema';
import { Model } from 'mongoose';

@Injectable()
export class PermissionsService {
  constructor(
    @InjectModel(Permission.name) private permissionModel: Model<Permission>,
  ) {}

  async createPermission(
    createPermissionDto: CreatePermissionDto,
  ): Promise<Permission> {
    const trimmedName = createPermissionDto.permission_name.trim();

    // Generate base ID
    let basePermissionId = trimmedName.toLowerCase().replace(/\s+/g, '_');
    let permissionId = basePermissionId;

    // Ensure uniqueness
    let counter = 1;
    while (await this.permissionModel.exists({ permission_id: permissionId, tenant_id: createPermissionDto.tenant_id })) {
      permissionId = `${basePermissionId}_${counter}`;
      counter++;
    }

    // Build new object instead of mutating DTO
    const newPermission = new this.permissionModel({
      permission_id: permissionId,
      permission_name: trimmedName,
      ...createPermissionDto,
    });

    return newPermission.save();
  }

  async findAllPermissions(tenant_id: string): Promise<Permission[]> {
    return this.permissionModel.find({ tenant_id }).exec();
  }

  async findPermissionById(id: string, tenant_id: string) {
    const permission = await this.permissionModel
      .findOne({ permission_id: id, tenant_id })
      .exec();
    if (!permission)
      throw new NotFoundException(`Permission with id ${id} not found`);
    return permission;
  }

  async updatePermissionById(
    id: string,
    tenant_id: string,
    updatePermissionDto: UpdatePermissionDto,
  ): Promise<Permission> {
    const updated = await this.permissionModel
      .findOneAndUpdate({ permission_id: id, tenant_id }, updatePermissionDto, {
        new: true,
      })
      .exec();
    if (!updated)
      throw new NotFoundException(`Permission with id ${id} not found`);
    return updated;
  }

  async deletePermission(id: string, tenant_id: string) {
    const Deleted = await this.permissionModel
      .findOneAndUpdate(
        { permission_id: id, tenant_id },
        { is_deleted: true },
        { new: true },
      )
      .exec();
    if (!Deleted)
      throw new NotFoundException(`Permission with id ${id} not found`);
    return Deleted;
  }

  async hardDeletePermission(id: string, tenant_id: string) {
    const hardDeleted = await this.permissionModel
      .findOneAndDelete({ permission_id: id, tenant_id })
      .exec();
    if (!hardDeleted)
      throw new NotFoundException(`Permission with id ${id} not found`);
    return hardDeleted;
  }
}
