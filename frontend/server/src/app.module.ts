import { Module, NestModule, MiddlewareConsumer } from '@nestjs/common';
import { AppController } from './app.controller';
import { AppService } from './app.service';
import { accessGuards } from './common/access/access.guard';
import { HelmetMiddleware } from './middleware/helmet.middleware';
import { LoggingMiddleware } from './middleware/logging.middleware';
import { ConfigModule } from '@nestjs/config';
import { checkSettings } from './common/config/settings';
import { MongoModule } from './database/mongo.module';
import { UsersModule } from './users/user.module';
import { AuthModule } from './auth/auth.module';
import { LoginCheckModule } from './auth/login-check.module';
import { TenantModule } from './tenants/tenant.module';
import { CategoriesModule } from './categories/categories.module';
import { ModelsModule } from './models/models.module';
import { RoleModule } from './role/role.module';
import { PermissionsModule } from './permissions/permissions.module';

@Module({
  imports: [
    ConfigModule.forRoot({
      isGlobal: true, // makes it available everywhere without re-import
      validate: checkSettings,
    }),
    MongoModule,
    UsersModule,
    LoginCheckModule,
    AuthModule,
    TenantModule,
    CategoriesModule,
    ModelsModule,
    RoleModule,
    PermissionsModule,
  ],
  controllers: [AppController],
  providers: [AppService, ...accessGuards],
})
export class AppModule implements NestModule {
  configure(consumer: MiddlewareConsumer) {
    consumer.apply(LoggingMiddleware, HelmetMiddleware).forRoutes('*');
  }
}
