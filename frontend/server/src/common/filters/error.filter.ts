import { ArgumentsHost, Catch, ExceptionFilter, HttpException, Logger } from '@nestjs/common';
import { randomBytes } from 'crypto';

/**
 * Expected errors (4xx) keep their message. Everything else is logged in full, and the user only gets
 * a short message with a reference number to find the log entry.
 */
@Catch()
export class ErrorFilter implements ExceptionFilter {
  private readonly logger = new Logger('Error');

  catch(error: any, host: ArgumentsHost) {
    const http = host.switchToHttp();
    const response = http.getResponse();
    if (response.headersSent) return response.end();

    if (error instanceof HttpException && error.getStatus() < 500) {
      const body = error.getResponse();
      return response
        .status(error.getStatus())
        .json(typeof body === 'string' ? { statusCode: error.getStatus(), message: body } : body);
    }

    const statusCode = error instanceof HttpException ? error.getStatus() : 500;
    const reference = randomBytes(4).toString('hex');
    const { method, path } = http.getRequest();
    this.logger.error(`[${reference}] ${method} ${path}: ${error?.message ?? error}`, error?.stack);
    response.status(statusCode).json({
      statusCode,
      message: `Something went wrong. Please try again. Reference: ${reference}`,
      reference,
    });
  }
}
