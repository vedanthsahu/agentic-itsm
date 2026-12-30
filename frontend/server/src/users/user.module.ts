import { Module } from '@nestjs/common';
import { MongooseModule } from '@nestjs/mongoose';
import { UsersService } from './user.service';
import { RoleModule } from '../role/role.module';
import { UserAdminService } from './user-admin.service';
import { UsersController } from './user.controller';
import { User, UserSchema } from './schemas/user.schema';

@Module({
  imports: [RoleModule, MongooseModule.forFeature([{ name: User.name, schema: UserSchema }])],
  providers: [UsersService, UserAdminService],
  controllers: [UsersController],
  exports: [UsersService],
})
export class UsersModule {}


// http://localhost:3000/api/users
