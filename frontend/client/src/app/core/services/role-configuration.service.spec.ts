import { TestBed } from '@angular/core/testing';

import { RoleConfigurationService } from './role-configuration.service';
import { testProviders } from '../../../testing/providers';

describe('RoleConfigurationService', () => {
  let service: RoleConfigurationService;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: testProviders });
    service = TestBed.inject(RoleConfigurationService);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
