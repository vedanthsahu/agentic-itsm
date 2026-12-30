import {
  Body,
  Controller,
  Delete,
  Get,
  Param,
  Patch,
  Post,
} from '@nestjs/common';
import type { LoggedInUser } from 'src/auth/login-check.service';
import { CurrentUser, LoggedIn, TenantAdmin, tenantFor } from 'src/common/access';
import { CategoriesService } from './categories.service';
import { AddCategoryDto, EditCategoryDto } from './dto/change-category.dto';
import { GetCategoriesDto } from './dto/get-categories.dto';

@Controller('categories')
export class CategoriesController {
  constructor(private readonly categoriesService: CategoriesService) {}

  // Get all categories for a tenant
  @LoggedIn()
  @Get(':tenantId')
  async getCategories(@CurrentUser() user: LoggedInUser, @Param() params: GetCategoriesDto) {
    return this.categoriesService.getCategoriesByTenant(tenantFor(user, params.tenantId));
  }

  // Add a new category (key-value pair)
  @TenantAdmin()
  @Post(':tenantId')
  addCategory(
    @CurrentUser() admin: LoggedInUser,
    @Param('tenantId') tenantId: string,
    @Body() body: AddCategoryDto,
  ) {
    const { permission, documentLabel } = body;
    return this.categoriesService.addCategory(tenantFor(admin, tenantId), permission, documentLabel);
  }

  // Edit category — can rename key or update value
  @TenantAdmin()
  @Patch(':tenantId/:oldKey')
  editCategory(
    @CurrentUser() admin: LoggedInUser,
    @Param('tenantId') tenantId: string,
    @Param('oldKey') oldKey: string,
    @Body() { newKey, newValue }: EditCategoryDto,
  ) {
    return this.categoriesService.editCategory(
      tenantFor(admin, tenantId),
      oldKey,
      newKey,
      newValue,
    );
  }

  // Delete a category by key
  @TenantAdmin()
  @Delete(':tenantId/:key')
  deleteCategory(
    @CurrentUser() admin: LoggedInUser,
    @Param('tenantId') tenantId: string,
    @Param('key') key: string,
  ) {
    return this.categoriesService.deleteCategory(tenantFor(admin, tenantId), key);
  }
}
