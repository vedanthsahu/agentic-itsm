import { ComponentFixture, TestBed } from '@angular/core/testing';

import { ServicenowComponent } from './servicenow.component';
import { testProviders } from '../../../testing/providers';

describe('ServicenowComponent', () => {
  let component: ServicenowComponent;
  let fixture: ComponentFixture<ServicenowComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ServicenowComponent],
      providers: testProviders,
    })
    .compileComponents();

    fixture = TestBed.createComponent(ServicenowComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
