import { Prop, Schema, SchemaFactory } from '@nestjs/mongoose';
import { Document } from 'mongoose';

@Schema({ timestamps: { createdAt: 'created_at', updatedAt: 'updated_at' } })
export class Permission extends Document {
  @Prop({ required: true })
  permission_id: string;

  @Prop({ required: true })
  permission_name: string;

  @Prop({ required: true })
  tenant_id: string;

  @Prop()
  description: string;

  @Prop()
  type: string;

  @Prop({ default: false })
  is_deleted: boolean;
}

export const PermissionSchema = SchemaFactory.createForClass(Permission);
