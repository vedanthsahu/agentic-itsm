import { HttpTestingController } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { SignUpComponent } from './sign-up.component';
import { testProviders } from '../../../../testing/providers';

describe('SignUpComponent', () => {
  let component: SignUpComponent;
  let fixture: ComponentFixture<SignUpComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SignUpComponent],
      providers: testProviders,
    })
    .compileComponents();

    fixture = TestBed.createComponent(SignUpComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  const answer = (options: object) => {
    TestBed.inject(HttpTestingController).expectOne((request) => request.url.endsWith('/auth/sign-up')).flush(options);
    fixture.detectChanges();
  };

  it('shows the form with the tenants when signing up is open', () => {
    answer({ open: true, tenants: [{ tenant_id: 't1', tenant_name: 'One' }] });
    expect(fixture.nativeElement.querySelector('form')).not.toBeNull();
    expect(component.tenants[0].tenant_name).toBe('One');
  });

  it('says whom to ask when signing up is closed', () => {
    answer({ open: false, tenants: [] });
    expect(fixture.nativeElement.querySelector('form')).toBeNull();
    expect(fixture.nativeElement.textContent).toContain('ask yours');
  });

  it('asks for at least 12 characters', () => {
    const password = component.signUpForm.controls['password'];
    password.setValue('11 letters.');
    expect(password.hasError('minlength')).toBeTrue();
    password.setValue('12 letters..');
    expect(password.valid).toBeTrue();
  });
});
