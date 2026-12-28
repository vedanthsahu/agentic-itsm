import { Injectable } from '@angular/core';
import { AuthService } from './auth.service';

/** Decides which parts of the page are shown. The server decides what is allowed. */
@Injectable({
  providedIn: 'root',
})
export class RoleAccessService {
  constructor(private authService: AuthService) {}

  canAccessModule(module: string): boolean {
    return !!this.authService.getUser()?.permissions?.includes(module);
  }
}
