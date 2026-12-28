import { Injectable, NotFoundException } from '@nestjs/common';
import { InjectModel } from '@nestjs/mongoose';
import { Model } from 'mongoose';
import { Role } from './schemas/role.schema';
import { CreateRoleDto } from './dto/create-role.dto';
import { UpdateRoleDto } from './dto/update-role.dto';

@Injectable()
export class RoleService {
  constructor(@InjectModel(Role.name) private roleModel: Model<Role>) {}

  async create(createRoleDto: CreateRoleDto): Promise<Role> {
    const baseRoleId = createRoleDto.role_name
      .trim()
      .toLowerCase()
      .replace(/[\s-]+/g, '_')
      .replace(/[^a-z0-9_]/g, '');

    // Step 2: Ensure role_id is unique within the tenant
    let uniqueRoleId = baseRoleId;
    let counter = 1;

    while (
      await this.roleModel.findOne({
        role_id: uniqueRoleId,
        tenant_id: createRoleDto.tenant_id,
      })
    ) {
      uniqueRoleId = `${baseRoleId}_${counter++}`;
    }

    // Step 3: Create and save the new role
    const role = new this.roleModel({
      ...createRoleDto,
      role_id: uniqueRoleId,
    });

    return role.save();
  }

  async findAll(): Promise<Role[]> {
    return this.roleModel.find().exec();
  }

  async findOneById(id: string): Promise<Role> {
    const role = await this.roleModel.findOne({ role_id: id }).exec();
    if (!role) throw new NotFoundException(`Role with id ${id} not found`);
    return role;
  }

  async findOneByIdAndTenant(id: string, tenantId: string): Promise<Role> {
    const role = await this.roleModel
      .findOne({ role_id: id, tenant_id: tenantId })
      .exec();
    if (!role) throw new NotFoundException(`Role with id ${id} not found`);
    return role;
  }

  /** Everything these roles allow together. Roles that no longer exist allow nothing. */
  async permissionsOf(roleIds: string[], tenantId: string): Promise<string[]> {
    const roles = await this.roleModel.find({ role_id: { $in: roleIds }, tenant_id: tenantId }).exec();
    return [...new Set(roles.flatMap((role) => role.permissions ?? []))];
  }

  async update(id: string, updateRoleDto: UpdateRoleDto): Promise<Role> {
    const updated = await this.roleModel
      .findOneAndUpdate({ role_id: id }, updateRoleDto, { new: true })
      .exec();
    if (!updated) throw new NotFoundException(`Role with id ${id} not found`);
    return updated;
  }

  async remove(id: string): Promise<Role> {
    const deleted = await this.roleModel
      .findOneAndDelete({ role_id: id })
      .exec();
    if (!deleted) throw new NotFoundException(`Role with id ${id} not found`);
    return deleted;
  }
}
