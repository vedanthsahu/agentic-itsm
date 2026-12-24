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
import { UsersService } from '../../core/services/users.service';
import { RoleConfigurationService } from '../../core/services/role-configuration.service';
import { first } from 'rxjs';
import { TenantService } from '../../core/services/tenant.service';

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
  rolesList:any[] = []
  tenantList:any [] =[]

  constructor(private fb: FormBuilder,
    private usersService: UsersService,
    private roleService:RoleConfigurationService,
    private tenantService: TenantService
  ) {}
  
ngOnInit() {
  const userData = JSON.parse(localStorage.getItem('user') || '{}');
  this.user = userData;
  this.usersService.getUserById(userData.user_email).subscribe((res:any)=>{
    console.log("Fetched user:",res)
    this.user = userData
  })

  this.profileForm = this.fb.group({
    firstName: [ '', Validators.required],
    lastName: [ '', Validators.required],
    tenantName: [ '', Validators.required],
    userID: ['', Validators.required],
    userEmail: ['', Validators.required],
    roles: ['',Validators.required]  
  });

  this.tenantService.getTenants().subscribe((res: any) => {
      this.tenantList = res
        .filter((data: any) => !data.is_deleted && data.tenant_id === this.user.tenant_id)
        .map((t:any)=> t.tenant_name);
      this.profileForm.patchValue({
        tenantName : this.tenantList,
      })
    });

  this.roleService.getAllRoles().subscribe((res: any) => {
    this.rolesList = res
      .filter((r: any) => !r.is_deleted && userData.roles.includes(r.role_id)).map((r: any) => r.role_name).join(', ');
      this.profileForm.patchValue({ 
      firstName : this.user.first_name,
      lastName : this.user.last_name,
      tenantName : this.tenantList,
      userID : this.user.user_id,
      userEmail : this.user.user_email,
      roles: this.rolesList
     });
    
  });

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
    console.log(this.profileForm.value);
    this.usersService.updateUser(this.user.user_email, {
      first_name: this.profileForm.value.firstName,
      last_name: this.profileForm.value.lastName,
    }).subscribe((res) => {
      console.log(res);
      this.user = res;
      localStorage.setItem('user', JSON.stringify(res));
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
