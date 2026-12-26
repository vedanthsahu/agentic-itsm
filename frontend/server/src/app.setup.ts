import { INestApplication, ValidationPipe } from '@nestjs/common';
import { ErrorFilter } from './common/filters/error.filter';

/** What every request goes through. Shared by main.ts and the tests. */
export function configureApp(app: INestApplication) {
  app.setGlobalPrefix('api');
  // Unknown fields are refused, so nobody can set a field that a form does not offer
  app.useGlobalPipes(new ValidationPipe({ whitelist: true, forbidNonWhitelisted: true }));
  app.useGlobalFilters(new ErrorFilter());
}
