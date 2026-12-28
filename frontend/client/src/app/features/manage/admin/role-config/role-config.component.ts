import { Component, OnInit } from '@angular/core';
import { FilterSectionComponent } from '../../../../shared/components/filter-section/filter-section.component';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { DialogService, DynamicDialogRef } from 'primeng/dynamicdialog';
import { DialogFormField } from '../../../../shared/components/dialog/dialog.interfaces';
import { DialogComponent } from '../../../../shared/components/dialog/dialog.component';
import { TableComponent } from '../../../../shared/components/table/table.component';
import { PermissionService } from '../../../../core/services/permission.service';
import { RoleConfigurationService } from '../../../../core/services/role-configuration.service';
import { ToastService } from '../../../../shared/services/toast.service';
import { ConfirmationService } from 'primeng/api';
import { AuthService } from '../../../../core/services/auth.service';

@Component({
  selector: 'app-role-config',
  standalone: true,
  imports: [FilterSectionComponent, TableComponent],
  templateUrl: './role-config.component.html',
  styleUrl: './role-config.component.scss',
})
export class RoleConfigComponent implements OnInit {
  formGroup: FormGroup = new FormGroup({});
  ref: DynamicDialogRef | undefined;
  tableData: any[] = [];
  categoriesList: any[] = [];
  permissionList: any[] = [];
  user: any;

  constructor(
    private formBuilder: FormBuilder,
    private dialogRef: DynamicDialogRef,
    private dialogService: DialogService,
    private permissionService: PermissionService,
    private roleService: RoleConfigurationService,
    private toastService: ToastService,
    private confirmationService: ConfirmationService,
    private authService: AuthService
  ) {}

  ngOnInit(): void {
    this.user = this.authService.getUser() ?? {};
    this.loadPermissions();
    this.getAllRoles();
  }

  getAllRoles() {
    this.roleService.getAllRoles().subscribe({
      next: (res: any) => {
        this.tableData = res.map((role: any) => this.getTableRowData(role));
      },
      error: (err) => {
        console.error('Error loading roles:', err);
      },
    });
  }

  getTableRowData(data: any) {
    return {
      role_id: data.role_id,
      role_name: data.role_name,
      description: data.description,
      permissions: data.permissions,
    };
  }

  loadPermissions() {
    this.permissionService.getPermissions().subscribe({
      next: (res: any) => {
        this.permissionList = res
          .filter((data: any) => !data.is_deleted && data.permission_id !== 'super_admin')
          .map((data: any) => ({
            label: data.permission_name, 
            value: data.permission_id,
          }));
      },
      error: (err) => {
        console.error('Failed to load permissions', err);
      },
    });
  }

  tableCols: any[] = [
    { field: 'role_name', header: 'Role Name' },
    { field: 'description', header: 'Description' },
    // { field: 'permissions', header: 'Permissions' },
    // { field: 'doc_categories', header: 'Document Categories' },
  ];

  createForm() {
    this.formGroup = this.formBuilder.group({
      role_name: ['', Validators.required],
      permissions: [[], Validators.required],
      // doc_categories: [[], Validators.required],
      description: [''],
    });
  }

  addDialog() {
    this.createForm();
    this.openDialog('Add Role', null);
  }

  editDialog(row: any, readOnlyFlag: boolean) {
    console.log(row);
    this.createForm();
    this.openDialog(
      `${readOnlyFlag ? 'View' : 'Edit'} Role`,
      row,
      readOnlyFlag
    );
  }

  openDialog(title: string, rowData: any, readOnlyFlag?: boolean) {
    const columns: DialogFormField[] = [
      {
        field: 'role_name',
        label: 'Role Name',
        type: 'text',
        required: true,
        span: 4,
      },
      {
        field: 'permissions',
        label: 'Permissions',
        placeholder: 'Select Permissions',
        type: 'multiselect',
        options: this.permissionList,
        required: true,
        span: 4,
      },
      // {
      //   field: 'doc_categories',
      //   label: 'Doc Categories',
      //   placeholder: 'Select Category',
      //   type: 'multiselect',
      //   options: this.categoriesList,
      //   required: true,
      //   span: 4,
      // },
      {
        field: 'description',
        label: 'Description',
        type: 'textarea',
        span: 12,
      },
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
      formData.tenant_id = this.user.tenant_id;
      console.log(formData);
      if (title.includes('Add')) {
        this.roleService.createRole(formData).subscribe((res: any) => {
          this.getAllRoles();
          this.toastService.success('Role added successfully');
        });
      } else {
        const roleId = data.formData.role_id;
        this.roleService.updateRole(roleId,formData).subscribe((res: any) => {
          this.getAllRoles();
          this.toastService.success('Role updated successfully');
        });
      }
    });
  }

  deleteRole(data: any) {
    this.confirmationService.confirm({
      message: `Are you sure you want to delete the role - <strong>${data.row.role_name}</strong>?`,
      header: 'Delete Permission?',
      icon: 'pi pi-exclamation-triangle',
      acceptButtonStyleClass: 'p-button-danger p-button-text',
      rejectButtonStyleClass: 'p-button-text p-button-text',
      acceptIcon: 'none',
      rejectIcon: 'none',
      accept: () => {
        this.roleService.deleteRole(data.row.role_id).subscribe((res: any) => {
          this.getAllRoles();
          this.toastService.success('Role deleted successfully');
        }); 
      }
    });   
  }
}
