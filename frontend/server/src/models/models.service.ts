import { Injectable, NotFoundException } from '@nestjs/common';
import { InjectModel } from '@nestjs/mongoose';
import { Model } from 'mongoose';
import { ModelEntity, ModelDocument } from './schemas/model.schema';
import { CreateModelDto } from './dto/create-model.dto';
import { UpdateModelDto } from './dto/update-model.dto';

@Injectable()
export class ModelsService {
  constructor(@InjectModel(ModelEntity.name) private modelRepo: Model<ModelDocument>) {}

  async create(createModelDto: CreateModelDto): Promise<ModelEntity> {
    const model = new this.modelRepo(createModelDto);
    return model.save();
  }

  async findAll(): Promise<ModelEntity[]> {
  return this.modelRepo.find({ $or: [{ is_deleted: false }, { is_deleted: { $exists: false } }] }).exec();
}


  async findOne(modelKey: string): Promise<ModelEntity> {
    const model = await this.modelRepo.findOne({ model_key: modelKey, is_deleted: false });
    if (!model) throw new NotFoundException('Model not found');
    return model;
  }

  async update(modelKey: string, updateDto: UpdateModelDto): Promise<ModelEntity> {
    const model = await this.modelRepo.findOneAndUpdate(
      { model_key: modelKey, is_deleted: false },
      updateDto,
      { new: true },
    );
    if (!model) throw new NotFoundException('Model not found');
    return model;
  }

  // Soft delete (mark is_deleted = true)
  async softDelete(modelKey: string): Promise<{ message: string }> {
    const model = await this.modelRepo.findOneAndUpdate(
      { model_key: modelKey, is_deleted: false },
      { is_deleted: true },
      { new: true },
    );
    if (!model) throw new NotFoundException('Model not found');
    return { message: 'Model soft deleted successfully' };
  }

  // Hard delete (permanent)
  async hardDelete(modelKey: string): Promise<{ message: string }> {
    const model = await this.modelRepo.findOneAndDelete({ model_key: modelKey });
    if (!model) throw new NotFoundException('Model not found');
    return { message: 'Model permanently deleted' };
  }
}
