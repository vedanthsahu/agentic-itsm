import { Component, OnInit } from '@angular/core';
import { FilterSectionComponent } from '../../../../shared/components/filter-section/filter-section.component';
import { TableComponent } from '../../../../shared/components/table/table.component';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { DialogService, DynamicDialogRef } from 'primeng/dynamicdialog';
import { DialogComponent } from '../../../../shared/components/dialog/dialog.component';
import { DialogFormField } from '../../../../shared/components/dialog/dialog.interfaces';
import { PermissionService } from '../../../../core/services/permission.service';
import { ToastService } from '../../../../shared/services/toast.service';
import { ConfirmationService } from 'primeng/api';
import { AuthService } from '../../../../core/services/auth.service';

@Component({
  selector: 'app-permission-config',
  standalone: true,
  imports: [FilterSectionComponent, TableComponent],
  templateUrl: './permission-config.component.html',
  styleUrl: './permission-config.component.scss',
})
export class PermissionConfigComponent implements OnInit {
  user: any;
  formGroup: FormGroup = new FormGroup({});
  ref: DynamicDialogRef | undefined;
  tableData: any[] = [];


  constructor(
    private formBuilder: FormBuilder,
    private dialogRef: DynamicDialogRef,
    private dialogService: DialogService,
    private confirmationService: ConfirmationService,
    private toastService: ToastService,
    private permissionService: PermissionService,
    private authService: AuthService
  ) {}

  ngOnInit(): void {
    this.getAllPermissions();
    this.user = this.authService.getUser();
  }

  getAllPermissions() {
    this.permissionService.getPermissions().subscribe((res: any) => {
      this.tableData = res.filter((data:any)=>!data.is_deleted  && data.permission_id !== 'super_admin').map((data: any) => ({
        permission_name: data.permission_name,
        permission_id: data.permission_id,
        description: data.description,
        type: data.type,
      }));
    }); 
  }

  tableCols: any[] = [
    { field: 'permission_id', header: 'Permission ID' },
    { field: 'permission_name', header: 'Permission Name' },
    { field: 'description', header: 'Description' },
    { field: 'type', header: 'Type' },
  ];

  createForm() {
    this.formGroup = this.formBuilder.group({
      permission_name: ['', Validators.required],
      description: [''],
      // type: [''],
    });
  }

  addDialog() {
    this.createForm();
    this.openDialog('Add Permission', null);
  }

  editDialog(row: any, readOnlyFlag: boolean) {
    this.createForm();
    this.openDialog(
      `${readOnlyFlag ? 'View' : 'Edit'} Permission`,
      row,
      readOnlyFlag
    );
  }

  openDialog(title: string, rowData: any, readOnlyFlag?: boolean) {
    const columns: DialogFormField[] = [
      {
        field: 'permission_name',
        label: 'Permission Name',
        type: 'text',
        required: true,
        span: 4,
      },
      // {
      //   field: 'type',
      //   label: 'Type',
      //   type: 'dropdown',
      //   options: [
      //     { label: 'UI', value: 'UI' },
      //     { label: 'Doc', value: 'doc' },
      //   ],
      //   placeholder: 'Select Type',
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
          const permissionObject= {
          permission_id:formData.permission_id,
          permission_name:formData.permission_name,
          description:formData.description,
          type:'ui',
          tenant_id: this.user.tenant_id
      }
      if (title.includes('Add')) {
        this.permissionService.addPermission(permissionObject).subscribe((res: any) => {
          this.toastService.success('Permission added successfully');
          this.getAllPermissions();
        });
      } else {
        const permissionId = permissionObject.permission_id;
        this.permissionService
          .updatePermission(permissionId, permissionObject)
          .subscribe((res: any) => {
            this.toastService.success('Permission updated successfully');
            this.getAllPermissions();
          });
      }
    });
  }

  deleteRole(data: any) {
    this.confirmationService.confirm({
      message: `Are you sure you want to delete the permission - <strong>${data.row.permission_name}</strong>?`,
      header: 'Delete Permission?',
      icon: 'pi pi-exclamation-triangle',
      acceptButtonStyleClass: 'p-button-danger p-button-text',
      rejectButtonStyleClass: 'p-button-text p-button-text',
      acceptIcon: 'none',
      rejectIcon: 'none',
      accept: () => {
        this.permissionService.deletePermission(data.row.permission_id).subscribe((res: any) => {
          this.toastService.success('Permission deleted successfully');
          this.getAllPermissions();
        });
      }
    });   
  }
}
