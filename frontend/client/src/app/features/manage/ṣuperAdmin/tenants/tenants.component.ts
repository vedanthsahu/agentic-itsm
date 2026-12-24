import { Component, model } from '@angular/core';
import { FilterSectionComponent } from '../../../../shared/components/filter-section/filter-section.component';
import {
  FormBuilder,
  FormGroup,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';
import { DialogService, DynamicDialogRef } from 'primeng/dynamicdialog';
import { TableComponent } from '../../../../shared/components/table/table.component';
import { TenantService } from '../../../../core/services/tenant.service';
import { DialogFormField } from '../../../../shared/components/dialog/dialog.interfaces';
import { DialogComponent } from '../../../../shared/components/dialog/dialog.component';
import { ToastService } from '../../../../shared/services/toast.service';
import { ConfirmationService } from 'primeng/api';
import { ModelService } from '../../../../core/services/model.service';

@Component({
  selector: 'app-tenants',
  standalone: true,
  imports: [FilterSectionComponent, TableComponent, ReactiveFormsModule],
  templateUrl: './tenants.component.html',
  styleUrl: './tenants.component.scss',
})
export class TenantsComponent {
  formGroup: FormGroup = new FormGroup({});
  ref: DynamicDialogRef | undefined; // reference for the dialog data
  tableData: any[] = [];
  modelsList: string[] = [];

  constructor(
    private dialogService: DialogService,
    private formBuilder: FormBuilder,
    private tenantService: TenantService,
    private toastService: ToastService,
    private confirmationService: ConfirmationService,
    private modelsService: ModelService
  ) {}

  ngOnInit(): void {
    this.getAllTenantDetails();
    this.modelsService.getModels().subscribe((res: any) => {
      this.modelsList = res.map((model: any) => model.model_name);
    });
  }

  getAllTenantDetails() {
    this.tenantService.getTenants().subscribe((res: any) => {
      console.log(res);
      this.tableData = res.map((data: any) => this.getTableRowData(data));
    });
  }

  createForm() {
    this.formGroup = this.formBuilder.group({
      tenant_name: ['', Validators.required],
      domain: ['', ],
      plan_type: ['', ],
      max_tokens_per_month: ['', ],
      max_users: ['', ],
      billing_email: [''],
      models: [''],
    });
  }

  getTableRowData(data: any) {
    console.log(data);
    return {
      tenant_name: data.tenant_name,
      tenant_id: data.tenant_id,
      domain: data.domain,
      plan_type: data.plan_type,
      max_tokens_per_month: data.max_tokens_per_month,
      max_users: data.max_users,
      billing_email: data.billing_email,
      models: data.models,
    };
  }

  tableCols: any[] = [
    { field: 'tenant_id', header: 'Tenant ID', type: 'text' },
    { field: 'tenant_name', header: 'Tenant Name', type: 'text' },
    { field: 'domain', header: 'Domain Name', type: 'text' },
    { field: 'plan_type', header: 'Plan Type', type: 'text' },
  ];

  addDialog() {
    this.createForm();
    this.openDialog('Add Tenant', null);
  }

  openDialog(title: string, rowData: any, readOnlyFlag?: boolean) {
    const columns: DialogFormField[] = [
      {
        field: 'tenant_name',
        label: 'Tenant Name',
        type: 'text',
        required: true,
        span: 4,
      },
      {
        field: 'domain',
        label: 'Domain Name',
        type: 'text',
        // required: true,
        span: 4,
      },
      {
        field: 'plan_type',
        label: 'Plan Type',
        type: 'dropdown',
        options: ['basic', 'standard', 'enterprise'],
        placeholder: 'Select Plan Type',
        // required: true,
        span: 4,
      },
      {
        field: 'max_tokens_per_month',
        label: 'Max Token per month',
        type: 'number',
        // required: true,
        span: 4,
      },
      {
        field: 'max_users',
        label: 'Max Users',
        type: 'number',
        // required: true,
        span: 4,
      },
      {
        field: 'billing_email',
        label: 'Biling Email',
        type: 'text',
        // required: true,
        span: 4,
      },
      {
        field: 'models',
        label: 'Model',
        type: 'dropdown',
        // required: true,
        options: this.modelsList,
        placeholder: 'Select Model',
        span: 4,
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
      console.log(data);
      if (!data) return;
      const formData = data.formData;
      if (title.includes('Add')) {
        this.tenantService.addTenant(formData).subscribe((res) => {
          this.toastService.success('New tenant added successfully !');
          this.getAllTenantDetails();
        });
      } else {
        const tenant_id = formData.tenant_id;
        this.tenantService
          .updateTenant(tenant_id, formData)
          .subscribe((res) => {
            this.toastService.success('Tenant updated successfully');
            this.getAllTenantDetails();
          });
      }
    });
  }

  editDialog(row: any, readOnlyFlag: boolean) {
    console.log(row, readOnlyFlag);
    this.createForm();
    this.openDialog(
      `${readOnlyFlag ? 'View' : 'Edit'} Tenant`,
      row,
      readOnlyFlag
    );
  }

  deleteTenant(data: any) {
    this.confirmationService.confirm({
      message: `Are you sure you want to delete <strong>${data.row.tenant_id}</strong>?`,
      header: 'Delete',
      icon: 'pi pi-exclamation-triangle',
      acceptButtonStyleClass: 'p-button-danger p-button-text',
      rejectButtonStyleClass: 'p-button-text p-button-text',
      acceptIcon: 'none',
      rejectIcon: 'none',
      accept: () => {
        this.tenantService.softDeleteTenant(data.row.tenant_id).subscribe({
          next: (res) => {
            this.toastService.success('Tenant deleted successfully');
            this.tableData = this.tableData.filter(
              (item) => item.tenant_id !== data.row.tenant_id
            );
          },
        });
      },
    });
  }
}
