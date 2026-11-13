import { Prop, Schema, SchemaFactory } from '@nestjs/mongoose';
import { Document } from 'mongoose';

export type ModelDocument = ModelEntity & Document;

@Schema({collection: 'models', timestamps: { createdAt: 'created_at', updatedAt: 'updated_at' } })
export class ModelEntity {
  @Prop({ required: true, unique: true })
  model_key: string;

  @Prop({ required: true })
  model_name: string; 

  @Prop({ required: false })
  model_version?: string | null; 

  @Prop({ required: false })
  provider?: string; 

  @Prop({ required: false })
  pricing?: string | null; 

  @Prop({ default: true })
  is_active: boolean;

  @Prop({ required: false })
  model_source?: string;

  @Prop({ default: false })
  is_deleted: boolean;
}

export const ModelSchema = SchemaFactory.createForClass(ModelEntity);
