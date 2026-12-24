import { TestBed } from '@angular/core/testing';

import { VoiceSupportService } from './voice-support.service';
import { testProviders } from '../../../testing/providers';

describe('VoiceSupportService', () => {
  let service: VoiceSupportService;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: testProviders });
    service = TestBed.inject(VoiceSupportService);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
