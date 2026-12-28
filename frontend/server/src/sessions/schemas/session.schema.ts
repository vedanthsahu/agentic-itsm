import { Prop, Schema, SchemaFactory } from '@nestjs/mongoose';
import { Document, Types } from 'mongoose';

/** One login on one device. The tokens themselves are never stored, only their hashes. */
@Schema({ timestamps: { createdAt: 'created_at', updatedAt: 'updated_at' } })
export class Session extends Document {
  @Prop({ type: Types.ObjectId, required: true })
  user_id: Types.ObjectId;

  /** The user's session_version at login. A password reset raises it there, which ends all older sessions. */
  @Prop({ required: true })
  version: number;

  /** The part of the token that stays the same, to recognise a token that was already replaced */
  @Prop({ required: true })
  family_hash: string;

  @Prop({ required: true })
  token_hash: string;

  @Prop()
  previous_hash?: string;

  @Prop()
  renewed_at?: Date;

  @Prop({ required: true })
  expires_at: Date;

  @Prop()
  ended_at?: Date;
}

export const SessionSchema = SchemaFactory.createForClass(Session);
// Older records have no family_hash, and an index would treat them as duplicates
SessionSchema.index({ family_hash: 1 }, { unique: true, partialFilterExpression: { family_hash: { $type: 'string' } } });
// MongoDB removes expired sessions
SessionSchema.index({ expires_at: 1 }, { expireAfterSeconds: 0 });
