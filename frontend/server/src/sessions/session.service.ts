import { Injectable, NotFoundException } from '@nestjs/common';
import { InjectModel } from '@nestjs/mongoose';
import { Model, Types } from 'mongoose';
import { Session, SessionDocument } from './schemas/session.schema';
import { CreateSessionDto } from './dto/create-session.dto';

@Injectable()
export class SessionService {
  constructor(
    @InjectModel(Session.name) private sessionModel: Model<SessionDocument>,
  ) {}

  // Create session
  async create(createSessionDto: CreateSessionDto): Promise<Session> {
    const session = new this.sessionModel({
      ...createSessionDto,
       _id: new Types.ObjectId(),
      metadata: {
        tags: createSessionDto.tags || [],
        topic: createSessionDto.topic || '',
        priority: createSessionDto.priority || 'medium',
      },
    });
    return session.save();
  }

  // Get session by ID
  async findById(id: string): Promise<Session> {
    const session = await this.sessionModel.findById(id);
    if (!session) {
      throw new NotFoundException('Session not found');
    }
    return session;
  }

  // Get all sessions
  async findAll(): Promise<Session[]> {
    return this.sessionModel.find().exec();
  }
}
