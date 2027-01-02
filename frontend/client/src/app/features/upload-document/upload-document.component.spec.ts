import { MessageService } from 'primeng/api';
import { Observable, of, throwError } from 'rxjs';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { UploadDocumentComponent } from './upload-document.component';
import { DocumentsService } from '../../core/services/documents.service';
import { testProviders } from '../../../testing/providers';

describe('UploadDocumentComponent', () => {
  let component: UploadDocumentComponent;
  let fixture: ComponentFixture<UploadDocumentComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [UploadDocumentComponent],
      providers: testProviders,
    })
    .compileComponents();

    fixture = TestBed.createComponent(UploadDocumentComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('keeps each category with its file when another file is removed', () => {
    component.selectedFiles = [new File([], 'a.txt'), new File([], 'b.txt')];
    component.selectedCategory = ['public', 'doc_hr'];
    component.removeFile(0);
    expect(component.selectedCategory).toEqual(['doc_hr']);
  });

  describe('after an upload', () => {
    let messages: any[];

    function upload(results: any[], answer: Observable<any> = of({ results })) {
      const service = TestBed.inject(DocumentsService);
      spyOn(service, 'getDocumentsInfo').and.returnValue(of([]));
      spyOn(service, 'uploadDocuments').and.returnValue(answer);
      messages = [];
      const messageService = fixture.debugElement.injector.get(MessageService);
      spyOn(messageService, 'add').and.callFake((message: any) => messages.push(message));
      component.selectedFiles = [new File([], 'a.txt')];
      component.selectedCategory = ['doc_hr'];
      component.uploadFiles();
    }

    it('does not reuse the categories for the next files', () => {
      upload([{ filename: 'a.txt', message: 'Success' }]);
      expect(messages[0].severity).toBe('success');
      expect(component.selectedCategory).toEqual([]);
    });

    it('says why each file failed, and which files were uploaded', () => {
      upload([
        { filename: 'scan.pdf', message: 'Upload failed', error: 'No readable text.' },
        { filename: 'a.exe', message: 'Upload failed', error: 'Unsupported file type.' },
        { filename: 'b.txt', message: 'Success' },
      ]);
      expect(messages.map((m) => [m.severity, m.detail])).toEqual([
        ['error', 'scan.pdf: No readable text.'],
        ['error', 'a.exe: Unsupported file type.'],
        ['success', 'Uploaded: b.txt'],
      ]);
    });

    it('warns about pages that search cannot find', () => {
      upload([{ filename: 'mixed.pdf', message: 'Success', warning: 'Page 2 is a picture.' }]);
      expect(messages.map((m) => [m.severity, m.detail])).toEqual([
        ['warn', 'mixed.pdf: Page 2 is a picture.'],
        ['success', 'Uploaded: mixed.pdf'],
      ]);
    });

    it('can be used again when the request fails', () => {
      upload([], throwError(() => 'offline'));
      expect(messages.map((m) => m.severity)).toEqual(['error']);
      expect(component.uploading).toBeFalse();
    });
  });
});
