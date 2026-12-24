import { TestBed } from '@angular/core/testing';

import { DocumentCategoryService } from './document-category.service';
import { testProviders } from '../../../testing/providers';

describe('DocumentCategoryService', () => {
  let service: DocumentCategoryService;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: testProviders });
    service = TestBed.inject(DocumentCategoryService);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
