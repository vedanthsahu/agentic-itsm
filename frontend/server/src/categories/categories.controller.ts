import {
  Body,
  Controller,
  Delete,
  Get,
  Param,
  Patch,
  Post,
} from '@nestjs/common';
import { CategoriesService } from './categories.service';
import { AddCategoryDto, EditCategoryDto } from './dto/change-category.dto';
import { GetCategoriesDto } from './dto/get-categories.dto';

@Controller('categories')
export class CategoriesController {
  constructor(private readonly categoriesService: CategoriesService) {}

  // Get all categories for a tenant
  @Get(':tenantId')
  async getCategories(@Param() params: GetCategoriesDto) {
    return this.categoriesService.getCategoriesByTenant(params.tenantId);
  }

  // Add a new category (key-value pair)
  @Post(':tenantId')
  addCategory(
    @Param('tenantId') tenantId: string,
    @Body() body: AddCategoryDto,
  ) {
    const { permission, documentLabel } = body;
    return this.categoriesService.addCategory(tenantId, permission, documentLabel);
  }

  // Edit category — can rename key or update value
  @Patch(':tenantId/:oldKey')
  editCategory(
    @Param('tenantId') tenantId: string,
    @Param('oldKey') oldKey: string,
    @Body() { newKey, newValue }: EditCategoryDto,
  ) {
    return this.categoriesService.editCategory(
      tenantId,
      oldKey,
      newKey,
      newValue,
    );
  }

  // Delete a category by key
  @Delete(':tenantId/:key')
  deleteCategory(
    @Param('tenantId') tenantId: string,
    @Param('key') key: string,
  ) {
    return this.categoriesService.deleteCategory(tenantId, key);
  }
}
