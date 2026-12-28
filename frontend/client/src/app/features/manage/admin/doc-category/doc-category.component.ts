import { Component } from '@angular/core';
import { FilterSectionComponent } from '../../../../shared/components/filter-section/filter-section.component';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { DialogService, DynamicDialogRef } from 'primeng/dynamicdialog';
import { ToastService } from '../../../../shared/services/toast.service';
import { ConfirmationService } from 'primeng/api';
import { DialogFormField } from '../../../../shared/components/dialog/dialog.interfaces';
import { DialogComponent } from '../../../../shared/components/dialog/dialog.component';
import { TableComponent } from '../../../../shared/components/table/table.component';
import { DocumentCategoryService } from '../../../../core/services/document-category.service';
import { PermissionService } from '../../../../core/services/permission.service';
import { AuthService } from '../../../../core/services/auth.service';

@Component({
  selector: 'app-doc-category',
  standalone: true,
  imports: [FilterSectionComponent, TableComponent],
  templateUrl: './doc-category.component.html',
  styleUrl: './doc-category.component.scss',
})
export class DocCategoryComponent {
  formGroup: FormGroup = new FormGroup({});
  ref: DynamicDialogRef | undefined;
  tableData: any[] = [];
  user: any;

  tableCols: any[] = [
    { field: 'doc_category_name', header: 'Document Category', type: 'text' },
    // { field: 'category_description', header: 'Category Description', type: 'text' },
  ];

  constructor(
    private dialogService: DialogService,
    private formBuilder: FormBuilder,
    private toastService: ToastService,
    private confirmationService: ConfirmationService,
    private documentCategoryService: DocumentCategoryService,
    private permissionService: PermissionService,
    private authService: AuthService
  ) {}

  ngOnInit(): void {
    this.user = this.authService.getUser() ?? {};
    this.getAlldocCategories();
  }

  getAlldocCategories() {
    this.documentCategoryService
      .getCategories(this.user.tenant_id)
      .subscribe((res: any) => {
        console.log(res);
        const categoryValues = Object.values(res.categories);
        this.tableData = categoryValues.map((value: any) =>
          this.getTableRowData(value)
        );
      });
  }

  getTableRowData(data: any) {
    // console.log(data);
    return {
      doc_category_name: data,
      // category_description: data.category_description,
    };
  }

  createForm() {
    this.formGroup = this.formBuilder.group({
      doc_category_name: ['', Validators.required],
    });
  }

  addDialog() {
    this.createForm();
    this.openDialog('Add Document Category', null);
  }

  openDialog(title: string, rowData: any, readOnlyFlag?: boolean) {
    const columns: DialogFormField[] = [
      {
        field: 'doc_category_name',
        label: 'Category Name',
        type: 'text',
        required: true,
        span: 6,
      },
      // {
      //   field: 'doc_category_desc',
      //   label: 'Category Description',
      //   type: 'textarea',
      //   span: 12,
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
    });

    this.ref.onClose.subscribe((data: any) => {
      if (!data) return;
      const permission = 'doc_' + data.formData.doc_category_name.toLowerCase().replace(/\s+/g, '_');
      const formData = {
        permission: permission,
        documentLabel: data.formData.doc_category_name,
      }
      const permissionObject= {
        permission_id:permission,
        permission_name:formData.documentLabel,
        description:'Permission for '+formData.documentLabel,
        type:'doc',
        tenant_id: this.user.tenant_id
      }
      console.log(formData);
      if (title.includes('Add')) {
        console.log(this.user.tenant_id);
        this.documentCategoryService
          .addCategory(this.user.tenant_id, formData)
          .subscribe((res: any) => {
            console.log(res);
            this.toastService.success('Document category added successfully');
          });
        this.permissionService.addPermission(permissionObject).subscribe((res: any) => {
          this.toastService.success('Permission added successfully');
        });
      } else {
        console.log(rowData,this.user.tenant_id);
        const oldCategory = rowData.row.doc_category_name;
        const oldPermission = 'doc_' + oldCategory.toLowerCase().replace(/\s+/g, '_');
        const obj={
          newKey: permission,
          newValue: formData.documentLabel
        }
        this.documentCategoryService
          .editCategory(
            this.user.tenant_id,
            oldPermission,
            obj
          )
          .subscribe((res: any) => {
            this.toastService.success('Document category updated successfully');
          });
        this.permissionService
          .updatePermission(permissionObject.permission_id, permissionObject)
          .subscribe((res: any) => {
            this.toastService.success('Permission updated successfully');
          });
      }
    });
  }

  editDialog(row: any) {
    console.log(row);
    this.createForm();
    this.openDialog('Edit Document Category', row);
  }

  deleteCategory(data: any) {
    this.confirmationService.confirm({
      message: `Are you sure you want to delete <strong>${data.row.doc_category_name}</strong>?`,
      header: 'Delete',
      icon: 'pi pi-exclamation-triangle',
      acceptButtonStyleClass: 'p-button-danger p-button-text',
      rejectButtonStyleClass: 'p-button-text p-button-text',
      acceptIcon: 'none',
      rejectIcon: 'none',
      accept: () => {
        const oldPermission = 'doc_' + data.row.doc_category_name.toLowerCase().replace(/\s+/g, '_');
        this.documentCategoryService
          .deleteCategory(this.user.tenant_id, oldPermission)
          .subscribe((res: any) => {
            this.toastService.success('Document category deleted successfully');
          });
        this.permissionService.deletePermission(oldPermission).subscribe((res: any) => {
          this.toastService.success('Permission deleted successfully');
        });
      },
    });
  }
}
