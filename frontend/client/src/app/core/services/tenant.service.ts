import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { pickFields } from '../../shared/utils/pick-fields';
import { environment } from '../../../environments/environment';

@Injectable({
  providedIn: 'root',
})
export class TenantService {
  /** An empty form field means "not given", so it is left out. */
  private filledFields(form: any) {
    const fields = ['tenant_name', 'domain', 'plan_type', 'max_tokens_per_month', 'max_users', 'billing_email', 'models'];
    return pickFields(form, fields.filter((field) => form[field] !== '' && form[field] !== null));
  }

  private baseUrl = `${environment.nodeApiUrl}/tenants`;

  constructor(private http: HttpClient) {}

  getTenants(): Observable<any> {
    return this.http.get<any>(`${this.baseUrl}`);
  }

  addTenant(tenant: any): Observable<any> {
    return this.http.post(`${this.baseUrl}`, this.filledFields(tenant));
  }

  getTenanatById(id:string): Observable<any>{
    return this.http.get(`${this.baseUrl}/${id}`);
  }

  updateTenant(id:string, data:any): Observable<any>{
    return this.http.patch(`${this.baseUrl}/${id}`, this.filledFields(data));
  }

  softDeleteTenant(id:string):Observable<any>{
    return this.http.delete(`${this.baseUrl}/${id}`);
  }

  hardDeleteTenant(id:string):Observable<any>{
    return this.http.delete(`${this.baseUrl}/${id}/hard`)
  }
}
