import { Prop, Schema, SchemaFactory } from '@nestjs/mongoose';

/** How often something was tried in the current time window. */
@Schema({ collection: 'login_attempts', versionKey: false })
export class LoginAttempt {
  // A hash, so that names and addresses are not stored in readable form
  @Prop({ type: String })
  _id: string;

  @Prop()
  count: number;

  @Prop()
  expires_at: Date;
}

export const LoginAttemptSchema = SchemaFactory.createForClass(LoginAttempt);
// MongoDB removes old counters by itself
LoginAttemptSchema.index({ expires_at: 1 }, { expireAfterSeconds: 0 });
