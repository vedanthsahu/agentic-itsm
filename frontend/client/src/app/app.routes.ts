import { Routes } from '@angular/router';
import { ForgotPasswordComponent } from './features/auth/forgot-password/forgot-password.component';
import { authGuard } from './core/guards/auth.guard';
import { noAuthGuard } from './core/guards/no-auth.guard';
import { roleGuard } from './core/guards/role.guard';

export const routes: Routes = [
  {
    path: 'auth',
    loadComponent: () =>
      import('./features/auth/auth.component').then((m) => m.AuthComponent),
    children: [
      {
        path: 'login',
        loadComponent: () =>
          import('./features/auth/login/login.component').then(
            (m) => m.LoginComponent
          ),
      },
      {
        path: 'sign-up',
        loadComponent: () =>
          import('./features/auth/sign-up/sign-up.component').then(
            (m) => m.SignUpComponent
          ),
      },
      {
        path: 'reset',
        loadComponent: () =>
          import(
            './features/auth/forgot-password/forgot-password.component'
          ).then((m) => ForgotPasswordComponent),
      },
    ],
    canActivate: [noAuthGuard],
  },
  {
    path: 'profile',
    loadComponent: () =>
      import('./features/profile/profile.component').then(
        (m) => m.ProfileComponent
      ),
    canActivate: [authGuard],
  },
  {
    path: 'upload',
    loadComponent: () =>
      import('./features/upload-document/upload-document.component').then(
        (m) => m.UploadDocumentComponent
      ),
    canActivate: [authGuard],
  },
  {
    path: 'voice',
    loadComponent: () =>
      import('./features/voice-support/voice-support.component').then(
        (m) => m.VoiceSupportComponent
      ),
    canActivate: [authGuard],
  },
  {
    path: 'servicenow-live',
    loadComponent: () =>
      import('./features/servicenow/servicenow.component').then(
        (m) => m.ServicenowComponent
      ),
    canActivate: [authGuard],
  },
  {
    path: 'servicenow-offline',
    loadComponent: () =>
      import('./features/servicenow/servicenow.component').then(
        (m) => m.ServicenowComponent
      ),
    canActivate: [authGuard],
  },
  {
    path: 'mortgage',
    loadComponent: () =>
      import('./features/mortgage/mortgage.component').then(
        (m) => m.MortgageComponent
      ),
    canActivate: [authGuard],
  },
  {
    path: 'superadmin',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/manage/manage.component').then(
        (m) => m.ManageComponent
      ),
    children: [
      {
        path: '',
        redirectTo: 'tenants',
        pathMatch: 'full',
      },
      {
        path: 'tenant-users',
        loadComponent: () =>
          import('./features/manage/ṣuperAdmin/tenant-users/tenant-users.component').then(
            (m) => m.TenantUsersComponent
          ),
      },
      {
        path: 'tenants',
        loadComponent: () =>
          import('./features/manage/ṣuperAdmin/tenants/tenants.component').then(
            (m) => m.TenantsComponent
          ),
      },
      {
        path: 'models',
        loadComponent: () =>
          import('./features/manage/ṣuperAdmin/models/models.component').then(
            (m) => m.ModelsComponent
          ),
      },
    ],
  },
  {
    path: 'admin',
    // canActivate: [authGuard],
    loadComponent: () =>
      import('./features/manage/manage.component').then(
        (m) => m.ManageComponent
      ),
    children: [
      {
        path: '',
        redirectTo: 'users',
        pathMatch: 'full',
      },
      {
        path: 'users',
        loadComponent: () =>
          import('./features/manage/admin/users/users.component').then(
            (m) => m.UsersComponent
          ),
      },
      {
        path: 'doc-category',
        loadComponent: () =>
          import('./features/manage/admin/doc-category/doc-category.component').then(
            (m) => m.DocCategoryComponent
          ),
      },
      {
        path: 'role-config',
        loadComponent: () =>
          import('./features/manage/admin/role-config/role-config.component').then(
            (m) => m.RoleConfigComponent
          ),
      },
      {
        path: 'permission-config',
        loadComponent: () =>
          import('./features/manage/admin/permission-config/permission-config.component').then(
            (m) => m.PermissionConfigComponent
          ),
      },

    ],
  },
  {
    path: '',
    children: [
      {
        path: 'dashboard',
        loadComponent: () =>
          import('./features/dashboard/dashboard.component').then(
            (m) => m.DashboardComponent
          ),
      },
      {
        path: '**',
        redirectTo: 'dashboard',
      },
    ],
    canActivate: [authGuard],
  },
];
