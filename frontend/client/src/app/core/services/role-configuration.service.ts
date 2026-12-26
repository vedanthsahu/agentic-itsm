import { Injectable } from '@angular/core';
import { pickFields } from '../../shared/utils/pick-fields';
import { environment } from '../../../environments/environment';
import { HttpClient } from '@angular/common/http';

@Injectable({
  providedIn: 'root'
})
export class RoleConfigurationService {
  private baseUrl = `${environment.nodeApiUrl}/role`;

  constructor(private http: HttpClient) { }

  getAllRoles() {
    return this.http.get<any>(`${this.baseUrl}/all`);
  }

  createRole(roleData: any) {
    return this.http.post<any>(`${this.baseUrl}`, roleData);
  } 

  updateRole(roleId: string, roleData: any) {
    return this.http.patch<any>(`${this.baseUrl}/${roleId}`, pickFields(roleData, ['role_name', 'permissions', 'description']));
  }

  deleteRole(roleId: string) {
    return this.http.delete<any>(`${this.baseUrl}/${roleId}`);
  }

  getRoleById(roleId: string) {
    return this.http.get<any>(`${this.baseUrl}/${roleId}`);
  }
}
