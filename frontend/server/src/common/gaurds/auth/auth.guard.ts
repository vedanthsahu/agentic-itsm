import { Injectable, CanActivate, ExecutionContext, UnauthorizedException } from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import * as jwt from 'jsonwebtoken';
import { IS_PUBLIC_KEY } from 'src/common/decorators/public.decorator';

@Injectable()
export class AuthGuard implements CanActivate {
   private JWT_SECRET = process.env.JWT_SECRET;

      constructor(private reflector:Reflector) {}
   
  canActivate(
    context: ExecutionContext,
  ): boolean | Promise<boolean>{

           // Check if route or controller has @Public()
          const isPublic = this.reflector.getAllAndOverride<boolean>(IS_PUBLIC_KEY, [
            context.getHandler(),
            context.getClass(),
          ]);
      
          if (isPublic) {
            // Skip auth for public routes
            return true;
          }


      const request = context.switchToHttp().getRequest();
      const authHeader = request.headers['authorization'];
  
      if (!authHeader) throw new UnauthorizedException('Missing Authorization header');
  
      const [bearer, token] = authHeader.split(' ');
      if (bearer !== 'Bearer' || !token) throw new UnauthorizedException('Invalid token format');
  
      try {
        const payload = jwt.verify(token, this.JWT_SECRET, { algorithms: ['HS256'] });
        request.user = payload;
        return true;
      } catch {
        throw new UnauthorizedException('Invalid or expired token');
      }
    }
  }
  