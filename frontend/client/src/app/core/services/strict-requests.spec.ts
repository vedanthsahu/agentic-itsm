import { HttpTestingController } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { testProviders } from '../../../testing/providers';
import { AuthService } from './auth.service';
import { DocumentCategoryService } from './document-category.service';
import { ModelService } from './model.service';
import { PermissionService } from './permission.service';
import { RoleConfigurationService } from './role-configuration.service';
import { TenantService } from './tenant.service';
import { UsersService } from './users.service';

// The server refuses fields it does not know. Edit dialogs hand over the whole table row.
describe('Requests to the strict server', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: testProviders });
    http = TestBed.inject(HttpTestingController);
  });

  const sentBody = () => http.expectOne(() => true).request.body;

  it('sends only the changeable fields of a user', () => {
    const row = { first_name: 'A', last_name: 'B', roles: ['user'], user_email: 'a@b.c', user_id: 'a', tenant_id: 't' };
    TestBed.inject(UsersService).updateUser('a@b.c', row).subscribe();
    expect(sentBody()).toEqual({ first_name: 'A', last_name: 'B', roles: ['user'] });
  });

  it('leaves out fields that were not given', () => {
    TestBed.inject(UsersService).updateUser('a@b.c', { first_name: 'A' }).subscribe();
    expect(Object.keys(sentBody())).toEqual(['first_name']);
  });

  it('sends only the changeable fields of a role', () => {
    const row = { role_id: 'r', role_name: 'R', permissions: ['p'], description: '', tenant_id: 't' };
    TestBed.inject(RoleConfigurationService).updateRole('r', row).subscribe();
    expect(sentBody()).toEqual({ role_name: 'R', permissions: ['p'], description: '' });
  });

  it('sends only the changeable fields of a permission', () => {
    const row = { permission_id: 'p', permission_name: 'P', description: 'd', type: 'ui', tenant_id: 't' };
    TestBed.inject(PermissionService).updatePermission('p', row).subscribe();
    expect(sentBody()).toEqual({ permission_name: 'P', description: 'd', type: 'ui' });
  });

  it('sends a changed category as the server expects it', () => {
    const change = { newKey: 'doc_a', newValue: 'A' };
    TestBed.inject(DocumentCategoryService).editCategory('t', 'doc_b', change).subscribe();
    expect(sentBody()).toEqual(change);
  });

  it('does not send the key of a changed model', () => {
    TestBed.inject(ModelService).updateModel('m', { model_key: 'm', model_name: 'M' }).subscribe();
    expect(sentBody()).toEqual({ model_name: 'M' });
  });

  it('leaves empty tenant fields out', () => {
    const form = { tenant_name: 'T', tenant_id: 't', domain: '', plan_type: '', max_users: null, billing_email: '' };
    TestBed.inject(TenantService).addTenant(form).subscribe();
    expect(sentBody()).toEqual({ tenant_name: 'T' });
    TestBed.inject(TenantService).updateTenant('t', { ...form, max_users: 5 }).subscribe();
    expect(sentBody()).toEqual({ tenant_name: 'T', max_users: 5 });
  });

  it('sends the reset code as text', () => {
    TestBed.inject(AuthService).resetPassword({ user_email: 'a@b.c', otp: 123456, password: 'p' }).subscribe();
    expect(sentBody()).toEqual({ user_email: 'a@b.c', otp: '123456', password: 'p' });
  });
});
