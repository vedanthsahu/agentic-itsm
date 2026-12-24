import { Prop, Schema, SchemaFactory } from '@nestjs/mongoose';
import { Document } from 'mongoose';

@Schema({ timestamps: { createdAt: 'created_at', updatedAt: 'updated_at' } })
export class Role extends Document {
  @Prop({ required: true })
  role_id: string; // e.g. tenant_admin, super_admin

  @Prop({ required: true })
  role_name: string;

  @Prop({ required: true })
  tenant_id: string;

  @Prop({ type: [String], default: [] })
  permissions: string[];

  // @Prop({ type: [String], default: [] })
  // doc_categories: string[];
  @Prop()
  description: string;

  @Prop({ default: false })
  is_system_role: boolean;
}

export const RoleSchema = SchemaFactory.createForClass(Role);
