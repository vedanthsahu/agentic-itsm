import { TestBed } from '@angular/core/testing';

import { VoiceSupportService } from './voice-support.service';

describe('VoiceSupportService', () => {
  let service: VoiceSupportService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(VoiceSupportService);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
