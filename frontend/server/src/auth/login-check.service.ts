import { Injectable } from '@nestjs/common';
import { RoleService } from '../role/role.service';
import { Session } from '../sessions/schemas/session.schema';
import { SessionService } from '../sessions/session.service';
import { User } from '../users/schemas/user.schema';
import { UsersService } from '../users/user.service';
import { LoginTokens } from './login-tokens';

/** Who is asking. Also what the web client gets to know about the person. */
export interface LoggedInUser {
  user_id: string;
  user_email: string;
  first_name: string;
  last_name: string;
  tenant_id: string;
  roles: string[];
  permissions: string[];
  preferences: Record<string, any>;
  session_id: string;
}

@Injectable()
export class LoginCheckService {
  constructor(
    private readonly tokens: LoginTokens,
    private readonly sessions: SessionService,
    private readonly users: UsersService,
    private readonly roles: RoleService,
  ) {}

  /** Asks the database each time, so that logging out, disabling a person or changing a role works at once. */
  async check(accessToken?: string): Promise<LoggedInUser | null> {
    const claims = this.tokens.read(accessToken);
    const session = claims && (await this.sessions.findActive(claims.sessionId));
    return session && this.userOf(session);
  }

  /** The person this session belongs to, or nobody if they may no longer use it. */
  async userOf(session: Session): Promise<LoggedInUser | null> {
    const user = await this.users.findActive({ _id: session.user_id });
    if (!user || (user.session_version ?? 0) !== session.version) {
      await this.sessions.end(session._id);
      return null;
    }
    return this.describe(user, session);
  }

  async describe(user: User, session: Session): Promise<LoggedInUser> {
    return {
      user_id: user.user_id,
      user_email: user.user_email,
      first_name: user.first_name,
      last_name: user.last_name,
      tenant_id: user.tenant_id,
      roles: user.roles,
      permissions: await this.roles.permissionsOf(user.roles, user.tenant_id),
      preferences: user.preferences,
      session_id: String(session._id),
    };
  }
}
