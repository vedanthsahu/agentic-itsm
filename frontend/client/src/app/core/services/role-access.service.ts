import { Injectable } from '@angular/core';

@Injectable({
  providedIn: 'root',
})
export class RoleAccessService {
  private accessControl: any = [];

  constructor() {}

  loadAccessControl() {
    const storedPermissions = localStorage.getItem('permissions');
    if (storedPermissions) {
      this.accessControl = JSON.parse(storedPermissions);
    } else {
      this.accessControl = [];
    }
  }

  canAccessModule(module: string): boolean {
    this.loadAccessControl();
    return this.accessControl?.includes(module);
  }
}
