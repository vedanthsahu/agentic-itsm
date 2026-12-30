import { Injectable, NotFoundException } from '@nestjs/common';
import { InjectModel } from '@nestjs/mongoose';
import { Model } from 'mongoose';
import { User } from './schemas/user.schema';

const ACTIVE = { is_deleted: false, is_active: { $ne: false } };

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

  async findAll(tenant_id?: string): Promise<User[]> {
    return this.userModel.find({ is_deleted: false, ...(tenant_id && { tenant_id }) }).exec();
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

  /** Finds a person who may use the app: not deleted and not disabled. */
  async findActive(filter: any): Promise<User | null> {
    return this.findOne({ ...filter, ...ACTIVE });
  }

  /** Does nothing if the password was changed in the meantime. */
  async replacePassword(id: unknown, oldHash: string, newHash: string) {
    await this.userModel.updateOne({ _id: id, password_hash: oldHash }, { $set: { password_hash: newHash } });
  }

  async setResetCode(id: unknown, codeHash: string, expires: Date) {
    await this.userModel.updateOne(
      { _id: id },
      { $set: { reset_code_hash: codeHash, reset_code_expires_at: expires, reset_code_tries: 0 } },
    );
  }

  /** Uses up one try. Returns nobody when there is no valid code or no try left. */
  async useResetTry(user_email: string, limit: number): Promise<User | null> {
    return this.userModel
      .findOneAndUpdate(
        {
          user_email,
          ...ACTIVE,
          reset_code_hash: { $type: 'string' },
          reset_code_expires_at: { $gt: new Date() },
          reset_code_tries: { $lt: limit },
        },
        { $inc: { reset_code_tries: 1 } },
        { new: true },
      )
      .exec();
  }

  /** Sets the new password, ends all sessions and removes the code in one step, so that a code works only once. */
  async finishReset(id: unknown, codeHash: string, passwordHash: string): Promise<boolean> {
    const { modifiedCount } = await this.userModel.updateOne(
      { _id: id, reset_code_hash: codeHash },
      {
        $set: { password_hash: passwordHash },
        $inc: { session_version: 1 },
        $unset: { reset_code_hash: 1, reset_code_expires_at: 1, reset_code_tries: 1 },
      },
    );
    return modifiedCount === 1;
  }
}
