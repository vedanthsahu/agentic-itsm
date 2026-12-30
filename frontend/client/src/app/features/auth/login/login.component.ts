import { CommonModule } from '@angular/common';
import { Component, OnDestroy, OnInit } from '@angular/core';
import {
  FormBuilder,
  FormGroup,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';
import { InputTextModule } from 'primeng/inputtext';
import { FloatLabelModule } from 'primeng/floatlabel';
import { Router, RouterModule } from '@angular/router';
import { DropdownModule } from 'primeng/dropdown';
import { AuthService } from '../../../core/services/auth.service';
import { ToastModule } from 'primeng/toast';
import { MessageService } from 'primeng/api';
import { RippleModule } from 'primeng/ripple';
import { Subscription } from 'rxjs';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [
    CommonModule,
    ReactiveFormsModule,
    InputTextModule,
    FloatLabelModule,
    RouterModule,
    DropdownModule,
    ToastModule,
    RippleModule
  ],
  providers:[],
  templateUrl: './login.component.html',
  styleUrl: './login.component.scss',
})
export class LoginComponent implements OnInit, OnDestroy {
  loginForm: FormGroup;
  canSignUp = false;
  subscription: Subscription = new Subscription()

  constructor(private authService: AuthService, 
     private readonly fb: FormBuilder,
     private router: Router, 
     private messageService: MessageService
    ) {
    this.loginForm = this.fb.group({
      loginId: ['', [Validators.required]],
      password: ['', Validators.required]
    });
  }

  ngOnInit() {
    // Without an answer, the link simply stays hidden
    this.subscription.add(this.authService.signUpOptions().subscribe({
      next: ({ open }) => (this.canSignUp = open),
      error: () => null,
    }));
  }

  onSubmit() {
    let data= this.loginForm.value
    const loginId = data.loginId ? data.loginId.trim().toLowerCase() : '';
    const obj={
      loginId:loginId,
      password:data.password,
    }
    this.subscription.add(
     this.authService.login(obj).subscribe({
      error: (err) => {
        alert(err.error.message)
      },
      complete: () => {
        this.router.navigate(['/dashboard']);
      },
    })
  )
  }

  ngOnDestroy(): void {
    this.subscription.unsubscribe()
  }
}
