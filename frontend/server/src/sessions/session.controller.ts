import { Body, Controller, Get, Param, Post } from '@nestjs/common';
import { SessionService } from './session.service';
import { CreateSessionDto } from './dto/create-session.dto';

@Controller('sessions')
export class SessionController {
  constructor(private readonly sessionService: SessionService) {}

  // Create session
  @Post()
  async create(@Body() createSessionDto: CreateSessionDto) {
    return this.sessionService.create(createSessionDto);
  }

  // Get session by ID
  @Get(':id')
  async getById(@Param('id') id: string) {
    return this.sessionService.findById(id);
  }

  // Get all sessions
  @Get()
  async getAll() {
    return this.sessionService.findAll();
  }
}
