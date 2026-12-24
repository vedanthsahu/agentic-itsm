import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { environment } from '../../../environments/environment';
import { Observable } from 'rxjs';

@Injectable({
  providedIn: 'root',
})
export class RoleService {
  constructor(private http: HttpClient) {}

  private baseurl = `${environment.nodeApiUrl}/role`;

  getRolePermissions(role: string, tenant_id: string): Observable<any> {
    return this.http.get(`${this.baseurl}?role=${role}&tenant_id=${tenant_id}`);
  }

  getAllRoles(): Observable<any> {
    return this.http.get(`${this.baseurl}`);
  }
}
