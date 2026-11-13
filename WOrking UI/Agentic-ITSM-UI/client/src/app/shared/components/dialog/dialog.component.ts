import { CommonModule } from '@angular/common';
import {
  ChangeDetectorRef,
  Component,
  CUSTOM_ELEMENTS_SCHEMA,
  Input,
  OnInit,
  ViewChild,
} from '@angular/core';
import { FormGroup, FormsModule, ReactiveFormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { CalendarModule } from 'primeng/calendar';
import { DialogModule } from 'primeng/dialog';
import { DropdownModule } from 'primeng/dropdown';
import { DynamicDialogConfig, DynamicDialogRef } from 'primeng/dynamicdialog';
import { FloatLabelModule } from 'primeng/floatlabel';
import { FileUpload, FileUploadModule } from 'primeng/fileupload';
import { InputTextModule } from 'primeng/inputtext';
import { InputTextareaModule } from 'primeng/inputtextarea';
import { RadioButtonModule } from 'primeng/radiobutton';
import { StyleClassModule } from 'primeng/styleclass';
import { DialogButton, DialogFormField } from './dialog.interfaces';
import { map, Observable, Subject, takeUntil, tap } from 'rxjs';
import { MultiSelectModule } from 'primeng/multiselect';

@Component({
  selector: 'app-company-dialog',
  standalone: true,
  imports: [
    ButtonModule,
    DialogModule,
    DropdownModule,
    FloatLabelModule,
    InputTextModule,
    InputTextareaModule,
    RadioButtonModule,
    StyleClassModule,
    FormsModule,
    ReactiveFormsModule,
    CommonModule,
    CalendarModule,
    FileUploadModule,
    MultiSelectModule
  ],
  templateUrl: './dialog.component.html',
  styleUrl: './dialog.component.scss',
})
export class DialogComponent implements OnInit {
  buttons: DialogButton[] = [];
  canUserToggleEdit: boolean = false;
  dialogData: any = {};
  dialogForm: FormGroup = new FormGroup({});
  isEditable: boolean = false;
  readonly: boolean = false;
  selectedFiles: File[] = [];
  dialogFormFields: DialogFormField[] = [];
  title: string = '';
  private destroy$ = new Subject<void>();

  constructor(
    public dialogRef: DynamicDialogRef,
    public config: DynamicDialogConfig,
    private readonly cdr: ChangeDetectorRef
  ) {}

  ngOnInit() {
    console.log('Dialog Config Data:', this.config.data);
    if (this.config.data) {
      if (this.config.data.formGroup) {
        this.dialogForm = this.config.data.formGroup;
      }
      this.dialogData = { ...this.dialogData, ...this.config.data.data };
      if (this.config.data?.columns?.length) {
        this.dialogFormFields = this.config.data.columns.map(
          (col: DialogFormField) => {
            if (
              col.type === 'dropdown' &&
              typeof col.optionsLoader === 'function'
            ) {
              return {
                ...col,
                options$: (col.optionsLoader() as Observable<any[]>).pipe(
                  tap((options) => {
                    if (options.length) {
                      const control = this.dialogForm.get(col.field);
                      const currentValue = control?.value;
                      const isValid = options.some(
                        (option) =>
                          this.getOptionValue(option, col.optionValue) ===
                          currentValue
                      );
                      if (!isValid) {
                        control?.setValue(null);
                      }
                    }
                  })
                ),
              };
            }
            return col;
          }
        );
      }
      this.buttons = this.config.data.buttons;
      this.readonly = this.config.data.readOnly;

      if (this.dialogForm) {
        if (this.dialogData) {
          this.dialogForm.patchValue(this.dialogData);
        }
        if (this.readonly) {
          console.log('Disabling form for read-only mode', this.dialogForm);
          this.dialogForm.disable();
        } else {
          this.dialogForm.enable();
        }

        if (this.dialogFormFields?.length) {
          this.dialogFormFields.forEach((field) => {
            const control = this.dialogForm.get(field.field);
            if (control && field.disabled) {
              control.disable({ emitEvent: false });
            } else if (control && !field.disabled && !this.readonly) {
              control.enable({ emitEvent: false });
            }
          });
        }

      }
    }
    //this.checkUserRole();
  }

  getOptionValue(option: any, optionValueKey: string | undefined): any {
    return optionValueKey ? option[optionValueKey] : option;
  }

  // checkUserRole(): void {
  //   const userValue = this.storageService.getSessionItem('user_role');
  //   this.canUserToggleEdit = userValue === 'user' ? false : true;
  // }

  hideDialog() {
    this.dialogRef.close();
  }

  submitForm() {
    const rawFormData = this.dialogForm.getRawValue();
    const adjustedFormData = { ...rawFormData };

    for (const key in adjustedFormData) {
      const value = adjustedFormData[key];
      if (value instanceof Date) {
        adjustedFormData[key] = this.forceToUTC(value);
      }
    }

    this.dialogRef.close({
      formData: { ...this.dialogData, ...adjustedFormData },
      index: this.config.data.index,
    });
  }

  toggleEditMode() {
    if (this.canUserToggleEdit) {
      this.isEditable = !this.isEditable;
      if (this.isEditable) {
        this.dialogForm.enable();
      } else {
        console.log('Switching to view mode');
        this.dialogForm.disable();
      }
    } 
    else {
      this.dialogForm.disable();
    }
  }

  onFileSelect(event: any, field: string) {
    this.dialogForm.controls[field].setValue(event.files[0]);
    this.selectedFiles = event.files;
    this.cdr.detectChanges();
  }

  onClearFiles() {
    this.selectedFiles = [];
  }

  clearFiles() {
    // this.fileUploader.clear(); // Clears selected files
    this.onClearFiles();
  }

  // Hack for timezone issue
  private forceToUTC(inputDate: Date): Date {
    return new Date(
      Date.UTC(
        inputDate.getFullYear(),
        inputDate.getMonth(),
        inputDate.getDate(),
        inputDate.getHours(),
        inputDate.getMinutes(),
        inputDate.getSeconds()
      )
    );
  }

  ngOnDestroy(): void {
    this.destroy$.next();
    this.destroy$.complete();
  }
}
