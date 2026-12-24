import {
  Controller,
  Get,
  Post,
  Body,
  Patch,
  Param,
  Delete,
} from '@nestjs/common';
import { PermissionsService } from './permissions.service';
import { CreatePermissionDto } from './dto/create-permission.dto';
import { UpdatePermissionDto } from './dto/update-permission.dto';

@Controller('permissions')
export class PermissionsController {
  constructor(private readonly permissionsService: PermissionsService) {}

  @Post()
  async createPermission(@Body() createPermissionDto: CreatePermissionDto) {
    return this.permissionsService.createPermission(createPermissionDto);
  }

  @Get()
  async getAllPermission() {
    return this.permissionsService.findAllPermissions();
  }

  @Get(':permission_id')
  async getPermission(@Param('permission_id') id: string) {
    return this.permissionsService.findPermissionById(id);
  }

  @Patch(':permission_id')
  async updatePermission(
    @Param('permission_id') id: string,
    @Body() updatePermissionDto: UpdatePermissionDto,
  ) {
    return this.permissionsService.updatePermissionById(
      id,
      updatePermissionDto,
    );
  }

  @Delete(':id')
  async deletePermission(@Param('id') id: string) {
    return this.permissionsService.deletePermission(id);
  }

  @Delete(':id/hard')
  async hardDeletePermission(@Param('id') id: string) {
    return this.permissionsService.hardDeletePermission(id);
  }
}
