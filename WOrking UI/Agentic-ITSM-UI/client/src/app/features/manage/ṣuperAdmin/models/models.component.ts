import { Component } from '@angular/core';
import { FilterSectionComponent } from '../../../../shared/components/filter-section/filter-section.component';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { DialogService, DynamicDialogRef } from 'primeng/dynamicdialog';
import { TableComponent } from '../../../../shared/components/table/table.component';
import { ModelService } from '../../../../core/services/model.service';
import { DialogFormField } from '../../../../shared/components/dialog/dialog.interfaces';
import { DialogComponent } from '../../../../shared/components/dialog/dialog.component';
import { ToastService } from '../../../../shared/services/toast.service';
import { ConfirmationService } from 'primeng/api';
import { TenantService } from '../../../../core/services/tenant.service';

@Component({
  selector: 'app-models',
  standalone: true,
  imports: [FilterSectionComponent, TableComponent],
  templateUrl: './models.component.html',
  styleUrl: './models.component.scss',
})
export class ModelsComponent {
  formGroup: FormGroup = new FormGroup({});
  ref: DynamicDialogRef | undefined;
  tableData: any[] = [];

  constructor(
    private dialogService: DialogService,
    private formBuilder: FormBuilder,
    private modelService: ModelService,
    private toastService: ToastService,
    private confirmationService: ConfirmationService,
    private tenantService: TenantService
  ) {}

  ngOnInit(): void {
    this.getAllmodels();
  }

  getAllmodels() {
    this.modelService.getModels().subscribe((res: any) => {
      this.tableData = res.map((data: any) => this.getTableRowData(data));
    });
  }

  createForm() {
    this.formGroup = this.formBuilder.group({
      model_name: ['', Validators.required],
      model_version: [''],
      model_key: ['', Validators.required],
      model_source: [''],
      provider: [''],
      pricing: [''],
    });
  }

  getTableRowData(data: any) {
    return {
      model_key: data.model_key,
      model_name: data.model_name,
      model_version: data.model_version,
      model_source: data.model_source,
      provider: data.provider,
      pricing: data.pricing,
    };
  }

  tableCols: any[] = [
    { field: 'model_key', header: 'Model Key', type: 'text' },
    { field: 'model_name', header: 'Model Name', type: 'text' },
    // { field: 'model_version', header: 'Model Version', type: 'text' },
    { field: 'model_source', header: 'Model Source', type: 'text' },
    { field: 'provider', header: 'Provider', type: 'text' },
    // { field: 'pricing', header: 'Pricing', type: 'text' },
  ];

  addDialog() {
    this.createForm();
    this.openDialog('Add Model', null);
  }

  openDialog(title: string, rowData: any, readOnlyFlag?: boolean) {
    const columns: DialogFormField[] = [
      {
        field: 'model_key',
        label: 'Model Key',
        type: 'text',
        required: true,
        disabled: rowData ? true : false,
        span: 4,
      },
      {
        field: 'model_name',
        label: 'Model Name',
        type: 'text',
        required: true,
        span: 4,
      },
      {
        field: 'model_version',
        label: 'Model Version',
        type: 'text',
        span: 4,
      },
      {
        field: 'model_source',
        label: 'Model Source',
        type: 'text',
        span: 4,
      },
      {
        field: 'provider',
        label: 'Provider',
        type: 'text',
        span: 4,
      },
      {
        field: 'pricing',
        label: 'Pricing',
        type: 'text',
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
      if (!data) return;
      const formData = data.formData;
      if (title.includes('Add')) {
        this.modelService.addModel(formData).subscribe((res: any) => {
          this.toastService.success('New Model added Successfully !!');
          this.getAllmodels();
        });
      } else {
        const modelKey = formData.model_key;
        this.modelService
          .updateModel(modelKey, formData)
          .subscribe((res: any) => {
            this.toastService.success('Model updated Successfully !!');
            this.getAllmodels();
          });
      }
    });
  }

  editDialog(row: any, readOnlyFlag: boolean) {
    this.createForm();
    this.openDialog(
      `${readOnlyFlag ? 'View' : 'Edit'} Model`,
      row,
      readOnlyFlag
    );
  }

  deleteModel(data: any) {
  this.tenantService.getTenants().subscribe((res: any) => {
    const modelExists = res.some(
      (model: any) => model.models === data.row.model_name
    );

    if (modelExists) {
      this.toastService.error('Model cannot be deleted');
      return;
    }

    this.confirmationService.confirm({
      message: `Are you sure you want to delete <strong>${data.row.model_key}</strong>?`,
      header: 'Delete',
      icon: 'pi pi-exclamation-triangle',
      acceptButtonStyleClass: 'p-button-danger p-button-text',
      rejectButtonStyleClass: 'p-button-text p-button-text',
      acceptIcon: 'none',
      rejectIcon: 'none',
      accept: () => {
        this.modelService.softDeleteModel(data.row.model_key).subscribe({
          next: (res) => {
            this.toastService.success('Model deleted successfully');
            this.tableData = this.tableData.filter(
              (item) => item.model_key !== data.row.model_key
            );
            this.getAllmodels();
          },
        });
      },
    });
  });
}

}
