import { Prop, Schema, SchemaFactory } from '@nestjs/mongoose';
import { Document, Types } from 'mongoose';

export type SessionDocument = Session & Document;

@Schema({ timestamps: { createdAt: 'created_at', updatedAt: 'updated_at' } })
export class Session {

  @Prop({ type: Types.ObjectId, auto: true })
  _id: Types.ObjectId;

  @Prop({ required: true })
  user_email: string;

  @Prop({ required: true })
  tenant_id: string;

  @Prop({ default: false })
  is_archived: boolean;
}

export const SessionSchema = SchemaFactory.createForClass(Session);
