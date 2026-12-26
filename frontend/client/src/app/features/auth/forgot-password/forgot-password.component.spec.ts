import { HttpTestingController } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { ForgotPasswordComponent } from './forgot-password.component';
import { testProviders } from '../../../../testing/providers';

describe('ForgotPasswordComponent', () => {
  let component: ForgotPasswordComponent;
  let fixture: ComponentFixture<ForgotPasswordComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ForgotPasswordComponent],
      providers: testProviders,
    })
    .compileComponents();

    fixture = TestBed.createComponent(ForgotPasswordComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('asks for at least 12 characters', () => {
    const password = component.resetForm.controls['newPassword'];
    password.setValue('11 letters.');
    expect(password.hasError('minlength')).toBeTrue();
    password.setValue('12 letters..');
    expect(password.valid).toBeTrue();
  });

  it('uses the same form of the e-mail address for the code and the new password', () => {
    const http = TestBed.inject(HttpTestingController);
    component.resetForm.patchValue({ email: 'Ann@Example.com' });
    component.onSubmitEmail();
    expect(http.expectOne((request) => request.url.endsWith('/forgot-password')).request.body.user_email).toBe('ann@example.com');
    component.resetForm.patchValue({ otp: 12345678, newPassword: 'correct horse battery' });
    component.onSubmitNewPassword();
    expect(http.expectOne((request) => request.url.endsWith('/reset-password')).request.body.user_email).toBe('ann@example.com');
  });
});
