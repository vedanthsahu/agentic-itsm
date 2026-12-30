import { Component, OnInit } from '@angular/core';
import { HeaderComponent } from '../../core/components/header/header.component';
import { ButtonModule } from 'primeng/button';
import {
  FormBuilder,
  FormGroup,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';
import { CommonModule } from '@angular/common';
import { AuthService } from '../../core/services/auth.service';

@Component({
  selector: 'app-profile',
  standalone: true,
  imports: [HeaderComponent, ButtonModule, ReactiveFormsModule, CommonModule],
  templateUrl: './profile.component.html',
  styleUrl: './profile.component.scss',
})
export class ProfileComponent implements OnInit {
  profileForm!: FormGroup;
  isEditing = false;
  user: any;

  constructor(private fb: FormBuilder,
    private authService: AuthService
  ) {}
  
ngOnInit() {
  this.user = this.authService.getUser() ?? {};

  this.profileForm = this.fb.group({
    firstName: [ '', Validators.required],
    lastName: [ '', Validators.required],
    tenantName: [ '', Validators.required],
    userID: ['', Validators.required],
    userEmail: ['', Validators.required],
    roles: ['',Validators.required]  
  });

  this.profileForm.patchValue({
    firstName: this.user.first_name,
    lastName: this.user.last_name,
    userID: this.user.user_id,
    userEmail: this.user.user_email,
  });
  this.authService.profile().subscribe(({ tenant_name, roles }) =>
    this.profileForm.patchValue({ tenantName: tenant_name, roles: roles.join(', ') }));

  this.profileForm.disable();
}


  toggleEdit() {
    this.profileForm.enable();
    this.isEditing = true;
    this.profileForm.get('userEmail')?.disable();
    this.profileForm.get('tenantName')?.disable();
    this.profileForm.get('userID')?.disable();
    this.profileForm.get('roles')?.disable();
  }

  onSubmit() {
    this.authService.changeProfile({
      first_name: this.profileForm.value.firstName,
      last_name: this.profileForm.value.lastName,
    }).subscribe(() => {
      this.user = this.authService.getUser();
      this.isEditing = false;
      this.profileForm.disable();
    });
    // this.profileForm.disable();
  }

  onCancel() {
    // this.profileForm.patchValue({
    //   firstName: this.user.first_name,
    //   lastName: this.user.last_name,
    //   tenantName: this.user.tenant_id,
    //   userID: this.user.user_id,
    //   userEmail: this.user.user_email,
    // });
    this.profileForm.disable();
    this.isEditing = false;
  }
}
