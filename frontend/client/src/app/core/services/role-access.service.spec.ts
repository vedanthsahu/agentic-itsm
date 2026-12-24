import { TestBed } from '@angular/core/testing';

import { RoleAccessService } from './role-access.service';
import { testProviders } from '../../../testing/providers';

describe('RoleAccessService', () => {
  let service: RoleAccessService;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: testProviders });
    service = TestBed.inject(RoleAccessService);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
