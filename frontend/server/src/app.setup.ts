import { INestApplication, ValidationPipe } from '@nestjs/common';
import { ErrorFilter } from './common/filters/error.filter';
import { checkOrigin } from './middleware/origin.middleware';

/** What every request goes through. Shared by main.ts and the tests. */
export function configureApp(app: INestApplication) {
  configureProxy(app);
  app.use(checkOrigin);
  app.setGlobalPrefix('api');
  // Unknown fields are refused, so nobody can set a field that a form does not offer
  app.useGlobalPipes(new ValidationPipe({ whitelist: true, forbidNonWhitelisted: true }));
  app.useGlobalFilters(new ErrorFilter());
}

/**
 * Behind a proxy, every request seems to come from the proxy. TRUST_PROXY is the number of proxies whose word about the
 * visitor's address is accepted. Without a proxy it must stay 0, because visitors could then invent an address.
 */
export function configureProxy(app: INestApplication) {
  app.getHttpAdapter().getInstance().set('trust proxy', Number(process.env.TRUST_PROXY || 0));
}
