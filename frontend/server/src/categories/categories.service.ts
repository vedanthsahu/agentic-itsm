import { ConflictException, Injectable, NotFoundException } from '@nestjs/common';
import { InjectModel } from '@nestjs/mongoose';
import { Model } from 'mongoose';
import { Category } from './schemas/category.schema';

@Injectable()
export class CategoriesService {
  constructor(
    @InjectModel(Category.name) private categoryModel: Model<Category>,
  ) {}

  // Get categories by tenant
  async getCategoriesByTenant(tenantId: string) {
    const record = await this.categoryModel.findOne({ tenant_id:tenantId });

    if (!record) {
      return { tenantId, categories: {} };
    }
    return {
      ...record.toObject(),
      categories: record.categories || {},
    };
  }

  // Add a new category (key-value pair)
  async addCategory(tenantId: string, key: string, value: string) {
    let categoryDoc = await this.categoryModel.findOne({ tenant_id: tenantId });

    // If tenant doesn't exist → create new document
    if (!categoryDoc) {
      const newDoc = new this.categoryModel({
        tenant_id: tenantId,
        categories: { [key]: value },
      });
      return newDoc.save();
    }

    if (!categoryDoc.categories) {
      categoryDoc.categories = {};
    }

    // If key already exists → throw error
    if (categoryDoc.categories[key]) {
      throw new ConflictException(
        `Category key '${key}' already exists for tenant '${tenantId}'`,
      );
    }

    // Add new key-value pair
    categoryDoc.categories[key] = value;
    categoryDoc.markModified('categories');
    await categoryDoc.save();

    return {
      message: `Category '${value}' added successfully`,
      categories: categoryDoc.categories,
    };
  }

  // Edit a category (rename key or update value)
  async editCategory(
    tenantId: string,
    oldKey: string,
    newKey: string,
    newValue: string,
  ) {
    const doc = await this.categoryModel.findOne({ tenant_id: tenantId });

    if (!doc) throw new NotFoundException(`Tenant '${tenantId}' not found`);

    if (!doc.categories || !doc.categories[oldKey]) {
      throw new NotFoundException(`Category key '${oldKey}' not found`);
    }

    // Handle key rename
    if (oldKey !== newKey) {
      // Prevent duplicate keys
      if (doc.categories[newKey]) {
        throw new ConflictException(`Category key '${newKey}' already exists`);
      }
      doc.categories[newKey] = newValue;
      delete doc.categories[oldKey];
      doc.markModified('categories');
    } else {
      // Just update the value
      doc.categories[oldKey] = newValue;
      doc.markModified('categories');
    }

    await doc.save();

    return {
      message: `Category updated successfully`,
      categories: doc.categories,
    };
  }

  // Delete a category by key
  async deleteCategory(tenantId: string, key: string) {
    const doc = await this.categoryModel.findOne({ tenant_id:tenantId });

    if (!doc) throw new NotFoundException(`Tenant '${tenantId}' not found`);

    if (!doc.categories || !doc.categories[key]) {
      throw new NotFoundException(`Category key '${key}' not found`);
    }

    delete doc.categories[key];
    doc.markModified('categories');

    await doc.save();

    return {
      message: `Category '${key}' deleted successfully`,
      categories: doc.categories,
    };
  }
}
