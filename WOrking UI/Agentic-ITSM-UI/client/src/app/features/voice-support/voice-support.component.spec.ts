import { ComponentFixture, TestBed } from '@angular/core/testing';

import { VoiceSupportComponent } from './voice-support.component';

describe('VoiceSupportComponent', () => {
  let component: VoiceSupportComponent;
  let fixture: ComponentFixture<VoiceSupportComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [VoiceSupportComponent]
    })
    .compileComponents();

    fixture = TestBed.createComponent(VoiceSupportComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
