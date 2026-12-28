import { Injectable, Logger } from '@nestjs/common';
import { InjectModel } from '@nestjs/mongoose';
import { createHash, randomBytes } from 'crypto';
import { Model } from 'mongoose';
import { Session } from './schemas/session.schema';

const SESSION_DAYS = 7;
// Two tabs can send the same token at the same moment. The second one is not a thief.
const OVERLAP_SECONDS = 10;

@Injectable()
export class SessionService {
  private readonly logger = new Logger(SessionService.name);

  constructor(@InjectModel(Session.name) private sessions: Model<Session>) {}

  /** Starts a session and returns the token that renews it. This is the only time the token is known here. */
  async start(user: { _id: unknown; session_version?: number }) {
    const family = newSecret();
    const token = `${family}.${newSecret()}`;
    const session = await this.sessions.create({
      user_id: user._id,
      version: user.session_version ?? 0,
      family_hash: hash(family),
      token_hash: hash(token),
      expires_at: new Date(Date.now() + SESSION_DAYS * 24 * 3600 * 1000),
    } as any);
    return { session, token };
  }

  /**
   * Exchanges a token for a new one; each works once. If an old one appears again, somebody copied it, so the session
   * ends for everybody. Within the overlap, the session is returned without a new token.
   */
  async renew(token: string): Promise<{ session: Session; token?: string } | null> {
    const [family] = token.split('.');
    const now = new Date();
    const active = { family_hash: hash(family), ended_at: null, expires_at: { $gt: now } };

    const next = `${family}.${newSecret()}`;
    const renewed = await this.sessions.findOneAndUpdate(
      { ...active, token_hash: hash(token) },
      { $set: { token_hash: hash(next), previous_hash: hash(token), renewed_at: now } },
      { new: true },
    );
    if (renewed) return { session: renewed, token: next };

    const overlap = new Date(now.getTime() - OVERLAP_SECONDS * 1000);
    const session = await this.sessions.findOne({ ...active, previous_hash: hash(token), renewed_at: { $gt: overlap } });
    if (session) return { session };

    const ended = await this.sessions.findOneAndUpdate(active, { $set: { ended_at: now } });
    if (ended) this.logger.warn(`Session ${ended._id} ended: a login token was used a second time.`);
    return null;
  }

  async findActive(id: string): Promise<Session | null> {
    return this.sessions.findOne({ _id: id, ended_at: null, expires_at: { $gt: new Date() } }).exec();
  }

  async end(id: unknown) {
    await this.sessions.updateOne({ _id: id, ended_at: null }, { $set: { ended_at: new Date() } });
  }

  /** Logging out also works with a token that was already replaced. */
  async endByToken(token: string) {
    await this.sessions.updateOne(
      { family_hash: hash(token.split('.')[0]), ended_at: null },
      { $set: { ended_at: new Date() } },
    );
  }
}

const newSecret = () => randomBytes(32).toString('base64url');
const hash = (text: string) => createHash('sha256').update(text).digest('hex');
