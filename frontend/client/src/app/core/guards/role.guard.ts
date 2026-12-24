import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';

export const roleGuard: CanActivateFn = (route, state) => {
  const router = inject(Router);

  try {
    // Read user from localStorage
    const userData = localStorage.getItem('user');
    if (!userData) {
      router.navigate(['/dashboard']);
      return false;
    }

    const user = JSON.parse(userData);
    const roles = user.roles || [];

    // Check if user has "superadmin" role
    const isSuperAdmin = roles.includes('superadmin');

    if (isSuperAdmin) {
      return true;
    } else {
      // Optional: Redirect unauthorized users
      router.navigate(['/dashboard']);
      return false;
    }
  } catch (error) {
    console.error('Error parsing user from localStorage', error);
    router.navigate(['/dashboard']);
    return false;
  }
};
