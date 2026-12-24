import { Controller, Get } from '@nestjs/common';
import { AppService } from './app.service';

@Controller()
export class AppController {
  constructor(private readonly appService: AppService) {}

  @Get()
  getHello() {
    return {
      message: 'AI Foundry NestJS API Server',
      version: '1.0.0',
      endpoints: {
        'GET /api/qa': 'Get all available questions',
        'GET /api/qa/:id': 'Get specific Q&A by ID',
        'POST /api/qa/ask': 'Ask a question and get answer',
      },
      usage: {
        'POST /api/qa/ask': {
          body: {
            question: 'Your question here',
          },
        },
      },
    };
  }

  @Get('health')
  getHealth() {
    return {
      status: 'OK',
      timestamp: new Date().toISOString(),
      uptime: process.uptime(),
    };
  }
}
