import type { CookieOptions, Request, Response } from 'express';
import { appUrl } from '../common/config/app-url';
import { ACCESS_MINUTES } from './login-tokens';

// __Host- makes the browser refuse the cookie unless it is encrypted and belongs to exactly this address. It needs https,
// so it is left out on localhost.
const secure = () => appUrl().startsWith('https:');
const cookieName = (kind: 'access' | 'refresh') => `${secure() ? '__Host-' : ''}itsm_${kind}`;

/** Scripts in the page cannot read these cookies, and other sites cannot send them with a form. */
const options = (): CookieOptions => ({ httpOnly: true, secure: secure(), sameSite: 'lax', path: '/' });

export interface NewLogin {
  accessToken: string;
  /** Missing when another tab renewed the session at the same moment and already received it */
  refreshToken?: string;
  expiresAt: Date;
}

export function setLoginCookies(response: Response, { accessToken, refreshToken, expiresAt }: NewLogin) {
  response.cookie(cookieName('access'), accessToken, { ...options(), maxAge: ACCESS_MINUTES * 60_000 });
  if (refreshToken) response.cookie(cookieName('refresh'), refreshToken, { ...options(), expires: expiresAt });
}

export function clearLoginCookies(response: Response) {
  response.clearCookie(cookieName('access'), options());
  response.clearCookie(cookieName('refresh'), options());
}

export function readLoginCookies(request: Pick<Request, 'headers'>): { access?: string; refresh?: string } {
  return { access: readCookie(request, cookieName('access')), refresh: readCookie(request, cookieName('refresh')) };
}

/** Our tokens only use characters that need no decoding. */
function readCookie({ headers }: Pick<Request, 'headers'>, name: string) {
  for (const part of (headers.cookie ?? '').split(';')) {
    const at = part.indexOf('=');
    if (at > 0 && part.slice(0, at).trim() === name) return part.slice(at + 1).trim() || undefined;
  }
  return undefined;
}
