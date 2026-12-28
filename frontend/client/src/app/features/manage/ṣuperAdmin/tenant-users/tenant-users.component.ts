import { Component } from '@angular/core';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { DialogService, DynamicDialogRef } from 'primeng/dynamicdialog';
import { ToastService } from '../../../../shared/services/toast.service';
import { ConfirmationService } from 'primeng/api';
import { DialogFormField } from '../../../../shared/components/dialog/dialog.interfaces';
import { DialogComponent } from '../../../../shared/components/dialog/dialog.component';
import { FilterSectionComponent } from '../../../../shared/components/filter-section/filter-section.component';
import { TableComponent } from '../../../../shared/components/table/table.component';
import { UsersService } from '../../../../core/services/users.service';
import { TenantService } from '../../../../core/services/tenant.service';
import { RoleConfigurationService } from '../../../../core/services/role-configuration.service';
import { AuthService } from '../../../../core/services/auth.service';

@Component({
  selector: 'app-tenant-users',
  standalone: true,
  imports: [FilterSectionComponent, TableComponent],
  templateUrl: './tenant-users.component.html',
  styleUrl: './tenant-users.component.scss'
})
export class TenantUsersComponent  {
  formGroup: FormGroup = new FormGroup({});
  ref: DynamicDialogRef | undefined;
  tableData: any[] = [];
  tenantList: any[] = [];
  rolesList: any[] = [];
  user: any;

  constructor(
    private dialogService: DialogService,
    private formBuilder: FormBuilder,
    private toastService: ToastService,
    private confirmationService: ConfirmationService,
    private usersService: UsersService,
    private tenantService: TenantService,
    private roleService: RoleConfigurationService,
    private authService: AuthService
  ) {}

  ngOnInit(): void {
    this.user = this.authService.getUser() ?? {};
    this.getAllUserDetails();
    this.loadRoles();
    this.loadTenants();
  }

  loadTenants() {
    this.tenantService.getTenants().subscribe((res: any) => {
      this.tenantList = res
        .filter((data: any) => !data.is_deleted )//&& data.tenant_id === this.user.tenant_id
        .map((data: any) => ({
          label: data.tenant_name,
          value: data.tenant_id,
        }));
    });
  }

  loadRoles() {
    this.roleService.getAllRoles().subscribe((res: any) => {
      this.rolesList = res
        .filter((data: any) => !data.is_deleted && data.role_id == 'tenant_admin')
        .map((data: any) => ({
          label: data.role_name,
          value: data.role_id,
        }));
    });
  }

  getAllUserDetails() {
  this.usersService.getUsers().subscribe((res: any) => {
    this.tableData = res
      .filter((data: any) => data.roles.includes('tenant_admin'))
      .map((data: any) => this.getTableRowData(data));
  });
}


  createForm() {
    this.formGroup = this.formBuilder.group({
      first_name: ['', Validators.required],
      last_name: ['', Validators.required],
      user_email: ['', Validators.required],
      // doc_categories: ['', Validators.required],
      tenant_id: ['', Validators.required],
      user_id: ['', Validators.required],
      roles: [''],
    });
  }

  getTableRowData(data: any) {
    return {
      first_name: data.first_name,
      last_name: data.last_name,
      user_email: data.user_email,
      roles: data.roles,
      tenant_id: data.tenant_id,
      user_id: data.user_id,
    };
  }

  tableCols: any[] = [
    { field: 'first_name', header: 'First Name', type: 'text' },
    { field: 'last_name', header: 'Last Name', type: 'text' },
    { field: 'user_email', header: 'Email', type: 'text' },
    // { field: 'user_id', header: 'User ID', type: 'text' },
    { field: 'tenant_id', header: 'Tenant', type: 'text' },
    // { field: 'roles', header: 'Role', type: 'text' },
  ];

  addDialog() {
    this.createForm();
    this.openDialog('Add User', null);
  }

  openDialog(title: string, rowData: any, readOnlyFlag?: boolean) {
    const columns: DialogFormField[] = [
      {
        field: 'first_name',
        label: 'First Name',
        type: 'text',
        required: true,
        span: 4,
      },
      {
        field: 'last_name',
        label: 'Last Name',
        type: 'text',
        required: true,
        span: 4,
      },
      {
        field: 'user_email',
        label: 'Email',
        type: 'text',
        required: true,
        span: 4,
        disabled: rowData ? true : false,
      },
      {
        field: 'user_id',
        label: 'User ID',
        type: 'text',
        required: true,
        span: 4,
        disabled: rowData ? true : false,
      },
      {
        field: 'tenant_id',
        label: 'Tenant',
        placeholder: 'Tenant',
        type: 'dropdown',
        options: this.tenantList,
        required: true,
        span: 4,
        disabled: rowData ? true : false,
      },
      // {
      //   field: 'roles',
      //   label: 'Roles',
      //   type: 'multiselect',
      //   options: this.rolesList,
      //   placeholder: 'Select Role',
      //   required: true,
      //   span: 4,
      // },
      // {
      //   field: 'doc_categories',
      //   label: 'Doc Categories',
      //   placeholder: 'Document Categories',
      //   type: 'multiselect',
      //   options: this.categoriesList,
      //   required: true,
      //   span: 4,
      // },
    ];

    const buttons = [
      { label: 'Cancel', action: () => {} },
      { label: title.includes('Add') ? 'Add' : 'Save', action: () => {} },
    ];

    this.ref = this.dialogService.open(DialogComponent, {
      header: title,
      width: '50%',
      data: {
        columns,
        buttons,
        readOnly: readOnlyFlag,
        formGroup: this.formGroup,
        data: rowData ? { ...rowData.row, _id: rowData.row._id } : null,
        index: rowData?.index,
      },
      contentStyle: { 'overflow-y': 'auto' },
      baseZIndex: 5000,
    });

    this.ref.onClose.subscribe((data: any) => {
      if (!data) return;
      const formData = data.formData;

      if (formData.roles && !Array.isArray(formData.roles)) {
        formData.roles = ['tenant_admin'];
      }
      if (title.includes('Add')) {
        this.usersService.addUser(formData).subscribe((res: any) => {
          this.toastService.success('User added successfully');
          this.getAllUserDetails();
        });
      } else {
        const email = formData.user_email;
        this.usersService.updateUser(email, formData).subscribe((res: any) => {
          this.toastService.success('User updated successfully');
          this.getAllUserDetails();
        });
      }
    });
  }

  editDialog(row: any, readOnlyFlag: boolean) {
    this.createForm();
    this.openDialog(
      `${readOnlyFlag ? 'View' : 'Edit'} User`,
      row,
      readOnlyFlag
    );
  }

  deleteUser(data: any) {
    this.confirmationService.confirm({
      message: `Are you sure you want to delete <strong>${data.row.first_name}</strong>?`,
      header: 'Delete',
      icon: 'pi pi-exclamation-triangle',
      acceptButtonStyleClass: 'p-button-danger p-button-text',
      rejectButtonStyleClass: 'p-button-text p-button-text',
      acceptIcon: 'none',
      rejectIcon: 'none',
      accept: () => {
        this.usersService.deleteUser(data.row.user_email).subscribe((res) => {
          this.toastService.success('User deleted successfully');
          this.getAllUserDetails();
        });
      },
    });
  }
}

