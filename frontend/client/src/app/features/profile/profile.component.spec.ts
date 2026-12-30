import { HttpTestingController } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { ProfileComponent } from './profile.component';
import { AuthService } from '../../core/services/auth.service';
import { testProviders } from '../../../testing/providers';

describe('ProfileComponent', () => {
  let component: ProfileComponent;
  let fixture: ComponentFixture<ProfileComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ProfileComponent],
      providers: testProviders,
    })
    .compileComponents();

    const user = { first_name: 'Ann', last_name: 'Lee', user_email: 'ann@example.com', user_id: 'ann', tenant_id: 't1', roles: ['user'] };
    spyOn(TestBed.inject(AuthService), 'getUser').and.returnValue(user as any);
    fixture = TestBed.createComponent(ProfileComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('works without admin rights: it only asks for the own profile', () => {
    const http = TestBed.inject(HttpTestingController);
    http.expectOne((request) => request.url.endsWith('/auth/profile')).flush({ tenant_name: 'One', roles: ['User', 'Helper'] });
    expect(component.profileForm.getRawValue()).toEqual({
      firstName: 'Ann', lastName: 'Lee', tenantName: 'One', userID: 'ann', userEmail: 'ann@example.com', roles: 'User, Helper',
    });
    component.toggleEdit();
    component.profileForm.patchValue({ firstName: 'Anna' });
    component.onSubmit();
    const change = http.expectOne((request) => request.url.endsWith('/auth/profile') && request.method === 'PATCH');
    expect(change.request.body).toEqual({ first_name: 'Anna', last_name: 'Lee' });
    change.flush({ first_name: 'Anna', last_name: 'Lee' });
    expect(component.isEditing).toBeFalse();
    http.verify();
  });
});
