import { HttpTestingController } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { LoginComponent } from './login.component';
import { testProviders } from '../../../../testing/providers';

describe('LoginComponent', () => {
  let component: LoginComponent;
  let fixture: ComponentFixture<LoginComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [LoginComponent],
      providers: testProviders,
    })
    .compileComponents();

    fixture = TestBed.createComponent(LoginComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('offers to register only when the server allows it', () => {
    const link = () => fixture.nativeElement.querySelector('.register');
    expect(link()).toBeNull();
    TestBed.inject(HttpTestingController).expectOne((request) => request.url.endsWith('/auth/sign-up')).flush({ open: true, tenants: [] });
    fixture.detectChanges();
    expect(link()).not.toBeNull();
  });
});
