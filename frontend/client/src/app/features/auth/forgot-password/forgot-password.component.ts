import { CommonModule } from '@angular/common';
import { Component } from '@angular/core';
import {
  ReactiveFormsModule,
  FormGroup,
  FormBuilder,
  Validators,
} from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { FloatLabelModule } from 'primeng/floatlabel';
import { InputTextModule } from 'primeng/inputtext';
import { MenubarModule } from 'primeng/menubar';
import { AuthService } from '../../../core/services/auth.service';
import { ToastService } from '../../../shared/services/toast.service';

@Component({
  selector: 'app-forgot-password',
  standalone: true,
  imports: [
    FloatLabelModule,
    CommonModule,
    ReactiveFormsModule,
    InputTextModule,
    MenubarModule,
  ],
  templateUrl: './forgot-password.component.html',
  styleUrl: './forgot-password.component.scss',
})
export class ForgotPasswordComponent {
  resetForm: FormGroup;
  vericationEmail: any;
  otpValue: any;
  otpCheck: any;
  OtpVerfied: boolean = false;

  constructor(
    private authService: AuthService,
    private readonly fb: FormBuilder,
    private router: Router,
    private toastService: ToastService
  ) {
    this.resetForm = this.fb.group({
      email: ['', [Validators.required, Validators.email]],
      otp: ['', Validators.required],
      newPassword: ['', [Validators.required, Validators.minLength(12)]],
      reEnterPassword: ['', Validators.required],
    });
  }

  onSubmitEmail() {
    this.vericationEmail = {
      email: this.resetForm.value.email,
    };
    const data = this.resetForm.value;
    this.resetForm.value.email = data.email
      ? data.email.trim().toLowerCase()
      : '';
    const obj = {
      user_email: this.resetForm.value.email,
    };
    this.authService.forgotPassword(obj).subscribe({
      next: (res) => {
        this.toastService.success(res.message);
      },
      error: (err) => {
        this.toastService.error(err.error.message);
      },
    });
  }

  onSubmitOtp() {
    this.otpValue = this.resetForm.value.otp;
    this.OtpVerfied = true;
  }

  onSubmitNewPassword() {
    let data = this.resetForm.value;
    const obj = {
      user_email: data.email.trim().toLowerCase(),
      otp: data.otp,
      password: data.newPassword,
    };
    this.authService.resetPassword(obj).subscribe({
      next: (res) => {
        this.toastService.success(res.message);
      },
      error: (err) => {
        this.toastService.error(err.error.message);
      },
      complete: () => {
        this.router.navigate(['/auth/login']);
      },
    });
  }

  onBackToEmail() {
    this.router.navigate(['/auth/login']);
  }
}
