import { CommonModule } from '@angular/common';
import { Component } from '@angular/core';
import {
  FormBuilder,
  FormGroup,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';
import { Router, RouterModule } from '@angular/router';
import { DropdownModule } from 'primeng/dropdown';
import { FloatLabelModule } from 'primeng/floatlabel';
import { InputTextModule } from 'primeng/inputtext';
import { AuthService } from '../../../core/services/auth.service';
import { TenantService } from '../../../core/services/tenant.service';
import { ToastService } from '../../../shared/services/toast.service';

@Component({
  selector: 'app-sign-up',
  standalone: true,
  imports: [
    CommonModule,
    ReactiveFormsModule,
    InputTextModule,
    FloatLabelModule,
    RouterModule,
    DropdownModule
  ],
  templateUrl: './sign-up.component.html',
  styleUrl: './sign-up.component.scss',
})
export class SignUpComponent {
  signUpForm: FormGroup;
  tenants:any[] = []

  constructor(private authService: AuthService,
    private readonly fb: FormBuilder,
    private router: Router,
    private tenantService:TenantService,
    private toastService: ToastService
  ) {
    this.signUpForm = this.fb.group({
      firstName: ['', [Validators.required]],
      lastName: ['', [Validators.required]],
      // userId:['', Validators.required],
      email: ['', [Validators.required, Validators.email]],
      selectedTenant: ['', Validators.required],
      password: ['', [Validators.required, Validators.minLength(12)]],
    });
  }
  
  ngOnInit() {
    this.getTenants();
  }

  getTenants(){
    this.tenantService.getTenants().subscribe({
      next: (res) => {
        this.tenants=res;
      },
      error: (err) => {
        // alert(err.error.message)
      }
    })
  }

  onSubmit(){
    let data= this.signUpForm.value
    const email = data.email ? data.email.trim().toLowerCase() : '';
    // const userId = data.userId ? data.userId.trim().toLowerCase() : '';

    const obj={
      "first_name":data.firstName,
      "last_name": data.lastName,
      "user_id": email,
      "user_email":email,
      "password": data.password,
      "tenant_id": data.selectedTenant.tenant_id,
    }
     this.authService.register(obj).subscribe({
      next: (res) => {
        localStorage.setItem('access_token',res.access_token);
      },
      error: (err) => {
        this.toastService.error(err.error.message);
      },
      complete: () => {
        this.toastService.success("User registered successfully");
        this.router.navigate(['/auth/login']);
      },
    });
  }
}
