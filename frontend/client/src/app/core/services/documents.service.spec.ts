import { TestBed } from '@angular/core/testing';

import { DocumentsService } from './documents.service';
import { testProviders } from '../../../testing/providers';

describe('DocumentsService', () => {
  let service: DocumentsService;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: testProviders });
    service = TestBed.inject(DocumentsService);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
