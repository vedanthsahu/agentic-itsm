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

  it('asks for at least 12 characters', () => {
    const password = component.signUpForm.controls['password'];
    password.setValue('11 letters.');
    expect(password.hasError('minlength')).toBeTrue();
    password.setValue('12 letters..');
    expect(password.valid).toBeTrue();
  });
});
