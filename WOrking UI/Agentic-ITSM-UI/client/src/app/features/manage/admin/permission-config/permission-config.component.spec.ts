import { ComponentFixture, TestBed } from '@angular/core/testing';

import { PermissionConfigComponent } from './permission-config.component';

describe('PermissionConfigComponent', () => {
  let component: PermissionConfigComponent;
  let fixture: ComponentFixture<PermissionConfigComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PermissionConfigComponent]
    })
    .compileComponents();

    fixture = TestBed.createComponent(PermissionConfigComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
