import { Injectable, NotFoundException } from '@nestjs/common';
import { InjectModel } from '@nestjs/mongoose';
import { Model } from 'mongoose';
import { User } from './schemas/user.schema';

@Injectable()
export class UsersService {
  constructor(@InjectModel(User.name) private userModel: Model<User>) {}

  async createUser(userData: Partial<User>): Promise<User> {
    const user = new this.userModel(userData);
    return user.save();
  }

  async findOne(filter: any): Promise<User | null> {
    return this.userModel.findOne(filter).exec();
  }

  async findById(id: string): Promise<User | null> {
    return this.userModel.findById(id).exec();
  }

  async findAll(): Promise<User[]> {
    return this.userModel.find({ is_deleted: false }).exec();
  }

  async updateUserByEmail(user_email: string, updateData: Partial<User>) {
    const user = await this.userModel.findOneAndUpdate(
      { user_email, is_deleted: false },
      { $set: updateData },
      { new: true },
    );
    if (!user)
      throw new NotFoundException(`User with email ${user_email} not found`);
    return user;
  }

  async deleteUserByEmail(user_email: string) {
    const user = await this.userModel.findOneAndUpdate(
      { user_email, is_deleted: false },
      { $set: { is_deleted: true, is_active: false } },
      { new: true },
    );
    if (!user)
      throw new NotFoundException(`User with email ${user_email} not found`);
    return { message: `User deleted successfully` };
  }

  async updatePassword(email: string, hashedPassword: string) {
    const user = await this.findOne({ user_email: email, is_deleted: false });
    if (!user) throw new NotFoundException('User not found');
    user.password_hash = hashedPassword;
    return user.save();
  }
}
