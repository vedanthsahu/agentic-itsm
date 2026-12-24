import { CommonModule } from '@angular/common';
import { Component, ElementRef, ViewChild } from '@angular/core';
import { FileUploadModule } from 'primeng/fileupload';
import { DocumentsService } from '../../core/services/documents.service';
import { ToastModule } from 'primeng/toast';
import { MessageService } from 'primeng/api';
import { ProgressSpinnerModule } from 'primeng/progressspinner';
import { DocumentsInfo } from '../../core/models/documentsInfo';
import { DropdownModule } from 'primeng/dropdown';
import { FormsModule } from '@angular/forms';
import { HeaderComponent } from '../../core/components/header/header.component';
import { AuthService } from '../../core/services/auth.service';
import { RoleAccessService } from '../../core/services/role-access.service';
import { DocumentCategoryService } from '../../core/services/document-category.service';

@Component({
  selector: 'app-upload-document',
  standalone: true,
  imports: [
    FileUploadModule,
    CommonModule,
    ToastModule,
    ProgressSpinnerModule,
    DropdownModule,
    FormsModule,
    HeaderComponent,
  ],
  providers: [MessageService, AuthService],
  templateUrl: './upload-document.component.html',
  styleUrl: './upload-document.component.scss',
})
export class UploadDocumentComponent {
  @ViewChild('fileInput', { static: false })
  fileInputRef!: ElementRef<HTMLInputElement>;
  selectedFiles: File[] = [];
  uploadSuccess = false;
  uploading = false;
  documentsInfo: DocumentsInfo[] = [];
  documentCategories: any[] = [];
  user: any;
  selectedCategory: string[] = [];
  documentUrl: string = '';
  acceptedTypes: string =
    '.pdf, application/pdf, .csv, text/csv, application/vnd.ms-excel, application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

  constructor(
    private documentsService: DocumentsService,
    private messageService: MessageService,
    private authService: AuthService,
    private roleAccessService: RoleAccessService,
    private documentCategoryService: DocumentCategoryService
  ) {}

  ngOnInit(): void {
    const userData = JSON.parse(localStorage.getItem('user') || '{}');
    this.user = userData;
    this.getDocumentsData();
    this.getAlldocCategories();
  }

  getAlldocCategories() {
    this.documentCategoryService
      .getCategories(this.user.tenant_id)
      .subscribe((res: any) => {
        // console.log(res);

        this.documentCategories = Object.entries(res.categories).map(
          ([key, value]) => ({
            label: value,
            value: key, 
          })
        );
        console.log('Dropdown categories:', this.documentCategories);
        console.log(this.selectedCategory);
      });
  }

  fileTypeValid = false;

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;

    if (input.files) {
      const newFiles = Array.from(input.files);

      this.selectedFiles = [...this.selectedFiles, ...newFiles];
    }

    const acceptedList = this.acceptedTypes
      .split(',')
      .map((type) => type.trim());

    // Filter out invalid files
    const validFiles: File[] = [];
    this.selectedFiles.forEach((file) => {
      const isValid =
        acceptedList.includes(file.type) ||
        acceptedList.some((ext) => file.name.toLowerCase().endsWith(ext));

      if (isValid) {
        validFiles.push(file);
      } else {
        this.messageService.add({
          severity: 'warn',
          summary: 'Invalid File',
          detail: `${file.name} is not an accepted file type`,
        });
      }
    });

    this.selectedFiles = validFiles;
    this.fileTypeValid = this.selectedFiles.length > 0;
    console.log('Final valid files:', this.selectedFiles);

    if (input) {
      input.value = '';
    }
  }

  removeFile(index: number): void {
    this.selectedFiles.splice(index, 1);
    this.selectedCategory.splice(index, 1);
  }

  uploadFiles(): void {
    this.uploading = true;

    const userData = localStorage.getItem('user');
    this.user = userData ? JSON.parse(userData) : null;

    // Fetch existing document info first
    this.documentsService.getDocumentsInfo().subscribe({
      next: (res) => {
        const existingFileNames = res.map((file: any) =>
          file.fileName);

        // Find duplicates between selected and existing
        const duplicateFiles = this.selectedFiles.filter((file) =>
          existingFileNames.includes(file.name)
        );

        if (duplicateFiles.length > 0) {
          // Show warning for duplicates
          const duplicateNames = duplicateFiles.map((f) => f.name).join(', ');
          this.messageService.add({
            severity: 'error',
            summary: 'Duplicate File(s) Found',
            detail: `The following file(s) already exist: ${duplicateNames}`,
          });

          this.uploading = false;
          return; // Stop upload process
        }

        // Proceed to upload if no duplicates
        const formData = new FormData();
        for (let i = 0; i < this.selectedFiles.length; i++) {
          formData.append('files', this.selectedFiles[i]);
          formData.append('categories', this.selectedCategory[i] || 'Public');
        }

        formData.append('tenant_id', this.user.tenant_id);
        formData.append('email_id', this.user.user_email);

        this.documentsService.uploadDocuments(formData).subscribe({
          next: (res: any) => {
            // The API answers 200 even when single files could not be processed
            const failed = (res?.results ?? [])
              .filter((result: any) => result.error)
              .map((result: any) => result.filename);
            this.messageService.add(
              failed.length > 0
                ? {
                    severity: 'error',
                    summary: 'Upload Failed',
                    detail: `Could not be processed: ${failed.join(', ')}`,
                  }
                : {
                    severity: 'success',
                    summary: 'Upload Successful',
                    detail: 'Your file(s) were uploaded successfully.',
                  }
            );
            this.selectedFiles = [];
            this.selectedCategory = [];
            this.getDocumentsData(); 
          },
          error: () => {
            this.messageService.add({
              severity: 'error',
              summary: 'Upload Failed',
              detail: 'Something went wrong while uploading.',
            });
          },
          complete: () => {
            this.uploading = false;
          },
        });
      },
      error: (err) => {
        console.error('Error fetching documents:', err);
        this.uploading = false;
      },
    });
  }

  getDocumentsData() {
    this.documentsService.getDocumentsInfo().subscribe(
      (res: any) => {
        this.documentsInfo = res;
        console.log(res);
      },
      (error) => {
        console.error('Error occured while fetching the documents info');
      }
    );
  }

  onUrlUpload() {
    console.log(this.documentUrl);
    this.documentUrl = '';
  }

  downloadDocument(fileId: string) {
    this.documentsService.downloadDocument(fileId).subscribe((response) => {
      // Get filename from Content-Disposition header
      const contentDisposition = response.headers.get('Content-Disposition');
      const filename =
        this.getFilenameFromDisposition(contentDisposition) ||
        'downloaded-file';

      // Fallback MIME type to force download
      const mimeType = response.body?.type || 'application/octet-stream';
      const blob = new Blob([response.body!], { type: mimeType });

      // Create object URL
      const url = window.URL.createObjectURL(blob);

      // Create anchor element and trigger download
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;

      // Force download (popup) by simulating a click
      a.style.display = 'none';
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);

      // Revoke object URL
      window.URL.revokeObjectURL(url);
    });
  }

  getFilenameFromDisposition(disposition: string | null): string | null {
    if (!disposition) return null;
    const match = disposition.match(/filename="?([^"]+)"?/);
    return match ? match[1] : null;
  }

  hasPermission(action: string): boolean {
    return this.roleAccessService.canAccessModule(action);
  }
}
