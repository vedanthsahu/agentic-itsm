import { Body, Controller, Get, Ip, Post } from '@nestjs/common';
import { AuthService } from './auth.service';
import { RegisterUserDto } from '../users/dto/register-user.dto';
import { LoginUserDto } from '../users/dto/login-user.dto';
import { ForgotPasswordDto } from '../users/dto/forgot-password.dto';
import { ResetPasswordDto } from '../users/dto/reset-password.dto';
import { SsoLoginDto } from 'src/users/dto/sso-login.dto';

@Controller('auth')
export class AuthController {
  constructor(private readonly authService: AuthService) {}

  @Post('register')
  async register(@Body() dto: RegisterUserDto) {
    return this.authService.registerUser(dto);
  }

  @Post('login')
  async login(@Body() dto: LoginUserDto, @Ip() address: string) {
    return this.authService.login(dto, address);
  }

  @Get('sso-login')
  async loginSSO() {
    return this.authService.ssoLogin()
  }

  @Post('sso-success')
  async ssoSuccess(@Body() dto: SsoLoginDto) {
    return this.authService.ssoSuccess(dto)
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
