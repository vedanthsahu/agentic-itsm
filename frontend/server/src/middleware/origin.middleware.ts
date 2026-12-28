import type { NextFunction, Request, Response } from 'express';
import { readLoginCookies } from '../auth/login-cookies';
import { appUrl } from '../common/config/app-url';

const READS = ['GET', 'HEAD', 'OPTIONS'];

/**
 * Stops other websites from changing something in the name of a logged-in visitor. Browsers name the website in `Origin`.
 * Programs without a browser send no `Origin`, which is fine as long as they do not use a login cookie.
 */
export function checkOrigin(request: Request, response: Response, next: NextFunction) {
  if (READS.includes(request.method)) return next();
  const { origin } = request.headers;
  const { access, refresh } = readLoginCookies(request);
  if (origin ? origin === appUrl() : !access && !refresh) return next();
  response.status(403).json({ statusCode: 403, message: `This request must come from ${appUrl()}.` });
}
