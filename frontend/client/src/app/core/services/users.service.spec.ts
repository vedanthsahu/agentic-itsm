import { TestBed } from '@angular/core/testing';

import { UsersService } from './users.service';
import { testProviders } from '../../../testing/providers';

describe('UsersService', () => {
  let service: UsersService;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: testProviders });
    service = TestBed.inject(UsersService);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
