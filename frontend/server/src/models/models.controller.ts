import { Body, Controller, Delete, Get, Param, Patch, Post, UseGuards } from '@nestjs/common';
import { ModelsService } from './models.service';
import { CreateModelDto } from './dto/create-model.dto';
import { UpdateModelDto } from './dto/update-model.dto';
import { AuthGuard, RolesPermissionsGuard } from 'src/common/gaurds';
import { Roles } from 'src/common/decorators';
import { UserRole } from 'src/common/enums/user-role.enum';


@UseGuards(AuthGuard)
@Controller('models')
export class ModelsController {
  constructor(private readonly modelsService: ModelsService) {}

  // @Roles(UserRole.SUPER_ADMIN)
  @Post()
  create(@Body() createModelDto: CreateModelDto) {
    return this.modelsService.create(createModelDto);
  }

  // @Roles(UserRole.SUPER_ADMIN)
  @Get()
  findAll() {
    return this.modelsService.findAll();
  }

  // @Roles(UserRole.SUPER_ADMIN)
  @Get(':modelKey')
  findOne(@Param('modelKey') modelKey: string) {
    return this.modelsService.findOne(modelKey);
  }

  // @Roles(UserRole.SUPER_ADMIN)
  @Patch(':modelKey')
  update(@Param('modelKey') modelKey: string, @Body() updateModelDto: UpdateModelDto) {
    return this.modelsService.update(modelKey, updateModelDto);
  }

  // @Roles(UserRole.SUPER_ADMIN)
  @Delete(':modelKey')
  softDelete(@Param('modelKey') modelKey: string) {
    return this.modelsService.softDelete(modelKey);
  }

  // @Roles(UserRole.SUPER_ADMIN)
  @Delete(':modelKey/hard')
  hardDelete(@Param('modelKey') modelKey: string) {
    return this.modelsService.hardDelete(modelKey);
  }

}
