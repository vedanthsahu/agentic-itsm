import { Body, Controller, Delete, Get, Param, Patch, Post } from '@nestjs/common';
import { ModelsService } from './models.service';
import { CreateModelDto } from './dto/create-model.dto';
import { UpdateModelDto } from './dto/update-model.dto';
import { SuperAdmin } from 'src/common/access';

@Controller('models')
export class ModelsController {
  constructor(private readonly modelsService: ModelsService) {}

  @SuperAdmin()
  @Post()
  create(@Body() createModelDto: CreateModelDto) {
    return this.modelsService.create(createModelDto);
  }

  @SuperAdmin()
  @Get()
  findAll() {
    return this.modelsService.findAll();
  }

  @SuperAdmin()
  @Get(':modelKey')
  findOne(@Param('modelKey') modelKey: string) {
    return this.modelsService.findOne(modelKey);
  }

  @SuperAdmin()
  @Patch(':modelKey')
  update(@Param('modelKey') modelKey: string, @Body() updateModelDto: UpdateModelDto) {
    return this.modelsService.update(modelKey, updateModelDto);
  }

  @SuperAdmin()
  @Delete(':modelKey')
  softDelete(@Param('modelKey') modelKey: string) {
    return this.modelsService.softDelete(modelKey);
  }

  @SuperAdmin()
  @Delete(':modelKey/hard')
  hardDelete(@Param('modelKey') modelKey: string) {
    return this.modelsService.hardDelete(modelKey);
  }

}
