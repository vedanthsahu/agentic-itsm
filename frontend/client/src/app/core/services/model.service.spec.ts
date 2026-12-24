import { TestBed } from '@angular/core/testing';

import { ModelService } from './model.service';
import { testProviders } from '../../../testing/providers';

describe('ModelService', () => {
  let service: ModelService;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: testProviders });
    service = TestBed.inject(ModelService);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
