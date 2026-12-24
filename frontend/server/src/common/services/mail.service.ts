import { Injectable, InternalServerErrorException } from '@nestjs/common';
import * as nodemailer from 'nodemailer';

@Injectable()
export class MailService {
  private transporter;

  constructor() {
    this.transporter = nodemailer.createTransport({
      service: 'gmail',
      auth: {
        user: process.env.SMTP_USER,
        pass: process.env.SMTP_PASS,
      },
    });
  }

  async sendResetOtp(to: string, otp: string) {
    const mailOptions = {
      from: `"AI-Foundry" <${process.env.SMTP_USER}>`,
      to,
      subject: 'AI-Foundry - Password Reset OTP',
      html: `
        <div style="font-family:Arial,sans-serif;line-height:1.5">
          <h2 style="color:#2c3e50">AI-Foundry</h2>
          <p>Hello,</p>
          <p>We received a request to reset your password. Use the OTP below to reset it:</p>
          <h1 style="color:#e67e22;letter-spacing:5px;">${otp}</h1>
          <p>This OTP is valid for <b>10 minutes</b>. If you didn’t request this, ignore this email.</p>
          <br/>
          <p>Thanks,<br/>The AI-Foundry Team</p>
        </div>
      `,
    };

    try {
      await this.transporter.sendMail(mailOptions);
    } catch (error) {
      throw new InternalServerErrorException('Failed to send email: ' + error.message);
    }
  }
}
