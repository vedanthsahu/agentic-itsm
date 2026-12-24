import { Prop, Schema, SchemaFactory } from '@nestjs/mongoose';
import { Document } from 'mongoose';

@Schema({
  collection: 'category',
  timestamps: { createdAt: 'createdDatetime', updatedAt: 'lastUpdateDatetime' },
})
export class Category extends Document {
  @Prop({ type: Object, required: true })
  categories: Record<string, string>; // key-value pairs: { key: displayName }

  @Prop({ type: String, required: true })
  tenant_id: string;
}

export const CategorySchema = SchemaFactory.createForClass(Category);
