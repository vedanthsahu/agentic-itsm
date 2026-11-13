import { Prop, Schema, SchemaFactory } from '@nestjs/mongoose';
import { Document } from 'mongoose';

export type TenantDocument = Tenant & Document;

@Schema({ timestamps: { createdAt: 'created_at', updatedAt: 'updated_at' } })
export class Tenant {
  @Prop({ required: true, unique: true })
  tenant_id: string;

  @Prop({ required: true })
  tenant_name: string;

  @Prop({ required: false })
  domain: string;

  @Prop({ required: false })
  plan_type: string;

  @Prop({ required: false })
  max_tokens_per_month: number;

  @Prop({ required: false })
  max_users: number;

  @Prop({
    type: {
      billing_email: { type: String, required: false },
    },
    required: false,
  })
  billing_info: {
    billing_email: string;
  };

  @Prop({ default: true })
  is_active: boolean;

  @Prop({
    type: {
      theme: { type: String, default: 'light' },
      language: { type: String, default: 'en' },
    },
  })
  preferences: {
    theme: string;
    language: string;
  };

  @Prop({ default: false })
  is_deleted: boolean;

  @Prop({ type: [String], default: [] })
  users: string[];

  @Prop({ type: String })
  models: string;
}

export const TenantSchema = SchemaFactory.createForClass(Tenant);
