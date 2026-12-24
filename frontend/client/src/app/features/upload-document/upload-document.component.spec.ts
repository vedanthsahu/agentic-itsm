import { MessageService } from 'primeng/api';
import { of } from 'rxjs';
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

    function upload(results: any[]) {
      const service = TestBed.inject(DocumentsService);
      spyOn(service, 'getDocumentsInfo').and.returnValue(of([]));
      spyOn(service, 'uploadDocuments').and.returnValue(of({ results }));
      messages = [];
      const messageService = fixture.debugElement.injector.get(MessageService);
      spyOn(messageService, 'add').and.callFake((message: any) => messages.push(message));
      localStorage.setItem('user', JSON.stringify({ tenant_id: 't', user_email: 'e@example.com' }));
      component.selectedFiles = [new File([], 'a.txt')];
      component.selectedCategory = ['doc_hr'];
      component.uploadFiles();
      localStorage.removeItem('user');
    }

    it('does not reuse the categories for the next files', () => {
      upload([{ filename: 'a.txt', message: 'Success' }]);
      expect(messages[0].severity).toBe('success');
      expect(component.selectedCategory).toEqual([]);
    });

    it('names the files that failed', () => {
      upload([{ filename: 'a.txt', message: 'Upload failed', error: 'x' }]);
      expect(messages.map((m) => m.severity)).toEqual(['error']);
      expect(messages[0].detail).toContain('a.txt');
    });
  });
});
