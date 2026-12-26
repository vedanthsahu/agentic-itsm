import { HttpException, HttpStatus, Injectable } from '@nestjs/common';
import { InjectModel } from '@nestjs/mongoose';
import { createHash } from 'crypto';
import { Model } from 'mongoose';
import { LoginAttempt } from './schemas/login-attempt.schema';

const WINDOW_MINUTES = 15;

@Injectable()
export class LoginLimitsService {
  constructor(@InjectModel(LoginAttempt.name) private attempts: Model<LoginAttempt>) {}

  /** Counts one try and refuses it when there were too many. Refused tries do not make the wait longer. */
  async take(key: string, limit: number) {
    // Two first tries at the same moment can both insert the counter. The one that loses finds it when it tries again.
    const { count, expires_at } = await this.count(key).catch((error) => {
      if (error?.code === 11000) return this.count(key);
      throw error;
    });
    if (count > limit) {
      const minutes = Math.max(1, Math.ceil((expires_at.getTime() - Date.now()) / 60_000));
      throw new HttpException(`Too many tries. Please try again in ${minutes} min.`, HttpStatus.TOO_MANY_REQUESTS);
    }
  }

  async clear(key: string) {
    await this.attempts.deleteOne({ _id: hash(key) });
  }

  /** Takes back one try, for example because the login worked. */
  async giveBack(key: string) {
    await this.attempts.updateOne({ _id: hash(key), count: { $gt: 0 } }, { $inc: { count: -1 } });
  }

  /** One database command, so that requests at the same moment cannot get the same number. */
  private count(key: string) {
    const running = { $gt: ['$expires_at', '$$NOW'] };
    const newEnd = { $add: ['$$NOW', WINDOW_MINUTES * 60_000] };
    return this.attempts
      .findOneAndUpdate(
        { _id: hash(key) },
        [
          {
            $set: {
              count: { $cond: [running, { $add: ['$count', 1] }, 1] },
              expires_at: { $cond: [running, '$expires_at', newEnd] },
            },
          },
        ],
        { upsert: true, new: true },
      )
      .exec();
  }
}

function hash(key: string) {
  return createHash('sha256').update(key).digest('hex');
}
