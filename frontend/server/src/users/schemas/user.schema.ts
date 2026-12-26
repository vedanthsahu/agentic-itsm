import { Prop, Schema, SchemaFactory } from '@nestjs/mongoose';
import { Document } from 'mongoose';

export type UserDocument = User & Document;

@Schema({ timestamps: { createdAt: 'created_at', updatedAt: 'updated_at' } })
export class User extends Document {

  @Prop({ required: false, unique: true })
  user_id: string;

  @Prop({ required: true, unique: true })
  user_email: string;

  @Prop({ required: true})
  first_name: string;

  @Prop({ required: true})
  last_name: string;

  @Prop({ })
  password_hash: string;

  @Prop({ default: true })
  is_active: boolean;

  @Prop({
    type: {
      theme: { type: String, default: 'light' },
      language: { type: String, default: 'en' },
      notifications: { type: Boolean, default: true },
    },
  })
  preferences: Record<string, any>;

  @Prop({ type: [String], default: ['user'] })
  roles: string[];

  @Prop({ default: false })
  is_deleted: boolean;

  @Prop({ required: true })
  tenant_id: string;


  @Prop({ required: false })
  reset_password_otp?: string;

  @Prop({ required: false })
  otp_expires_at?: Date;

}

export const UserSchema = SchemaFactory.createForClass(User);

// Never leave the server. access_token is no longer stored, but older records still have it.
const PRIVATE_FIELDS = ['password_hash', 'access_token', 'reset_password_otp', 'otp_expires_at'];
UserSchema.set('toJSON', {
  transform: (_doc, answer: Record<string, any>) => {
    for (const field of PRIVATE_FIELDS) delete answer[field];
    return answer;
  },
});
