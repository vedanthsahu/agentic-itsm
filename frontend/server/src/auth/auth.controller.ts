import { Body, Controller, Get, Header, HttpCode, Ip, Post, Req, Res, UnauthorizedException, UseGuards } from '@nestjs/common';
import type { Request, Response } from 'express';
import { AuthGuard } from 'src/common/gaurds';
import { AuthService } from './auth.service';
import { clearLoginCookies, readLoginCookies, setLoginCookies } from './login-cookies';
import { RegisterUserDto } from '../users/dto/register-user.dto';
import { LoginUserDto } from '../users/dto/login-user.dto';
import { ForgotPasswordDto } from '../users/dto/forgot-password.dto';
import { ResetPasswordDto } from '../users/dto/reset-password.dto';

@Controller('auth')
export class AuthController {
  constructor(private readonly authService: AuthService) {}

  @Post('register')
  async register(@Body() dto: RegisterUserDto) {
    return this.authService.registerUser(dto);
  }

  /** The tokens are only in the cookies, never in the answer. */
  @Post('login')
  @Header('Cache-Control', 'no-store')
  async login(@Body() dto: LoginUserDto, @Ip() address: string, @Res({ passthrough: true }) response: Response) {
    const { user, ...login } = await this.authService.login(dto, address);
    setLoginCookies(response, login);
    return { message: 'Login successful', user };
  }

  /** Continues the session when the short-lived token has expired. */
  @Post('refresh')
  @HttpCode(200)
  @Header('Cache-Control', 'no-store')
  async refresh(@Req() request: Request, @Res({ passthrough: true }) response: Response) {
    const result = await this.authService.renew(readLoginCookies(request).refresh);
    if (!result) {
      clearLoginCookies(response);
      throw new UnauthorizedException('Please log in.');
    }
    const { user, ...login } = result;
    setLoginCookies(response, login);
    return { user };
  }

  @Post('logout')
  @HttpCode(200)
  async logout(@Req() request: Request, @Res({ passthrough: true }) response: Response) {
    await this.authService.logout(readLoginCookies(request));
    clearLoginCookies(response);
    return { message: 'Logged out' };
  }

  @Get('me')
  @UseGuards(AuthGuard)
  @Header('Cache-Control', 'no-store')
  me(@Req() request: any) {
    return { user: request.user };
  }

  @Post('forgot-password')
  async forgotPassword(@Body() dto: ForgotPasswordDto, @Ip() address: string) {
    return this.authService.forgotPassword(dto, address);
  }

  @Post('reset-password')
  async resetPassword(@Body() dto: ResetPasswordDto, @Ip() address: string) {
    return this.authService.resetPassword(dto, address);
  }
}
