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
import { ActivatedRoute, Router, RouterModule } from '@angular/router';
import { DropdownModule } from 'primeng/dropdown';
import { AuthService } from '../../../core/services/auth.service';
import { ToastModule } from 'primeng/toast';
import { MessageService } from 'primeng/api';
import { RippleModule } from 'primeng/ripple';
import { Subscription, take } from 'rxjs';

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
export class LoginComponent implements OnInit, OnDestroy{
  loginForm: FormGroup;
  tenants = []
  subscription: Subscription = new Subscription()

  constructor(private authService: AuthService, 
     private readonly fb: FormBuilder,
     private router: Router, 
     private messageService: MessageService,
     private readonly route: ActivatedRoute
    ) {
    this.loginForm = this.fb.group({
      loginId: ['', [Validators.required]],
      password: ['', Validators.required]
    });
  }

  ngOnInit() {
    this.subscription.add(
      this.route.queryParamMap.subscribe(params => {
        const token = params.get('token')
        if(token){
          this.ssoSuccess(token)
        }
      })
    )
  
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
      next: (res) => {
        this.authService.setUser(res);
        localStorage.setItem('user', JSON.stringify(res.user));
        localStorage.setItem('permissions', JSON.stringify(res.user.permissions));
        localStorage.setItem('access_token',res.access_token);
      },
      error: (err) => {
        alert(err.error.message)
      },
      complete: () => {
        this.authService.userLoggedIn.next(true);
        this.router.navigate(['/dashboard']);
      },
    })
  )
  }

  onSSOLogin() {
    this.subscription.add(
      this.authService.ssoLogin().pipe(take(1)).subscribe()
    )
  }

  ssoSuccess(token:string) {
    this.subscription.add(
      this.authService.ssoSuccess(token).pipe(take(1)).subscribe()
    )
  }

  ngOnDestroy(): void {
    this.subscription.unsubscribe()
  }
}
