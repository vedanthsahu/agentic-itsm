import { TestBed } from '@angular/core/testing';

import { TenantService } from './tenant.service';
import { testProviders } from '../../../testing/providers';

describe('TenantService', () => {
  let service: TenantService;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: testProviders });
    service = TestBed.inject(TenantService);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
