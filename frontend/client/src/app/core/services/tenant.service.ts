import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

@Injectable({
  providedIn: 'root',
})
export class TenantService {
  private baseUrl = `${environment.nodeApiUrl}/tenants`;

  constructor(private http: HttpClient) {}

  getTenants(): Observable<any> {
    return this.http.get<any>(`${this.baseUrl}`);
  }

  addTenant(tenant: any): Observable<any> {
    return this.http.post(`${this.baseUrl}`, tenant);
  }

  getTenanatById(id:string): Observable<any>{
    return this.http.get(`${this.baseUrl}/${id}`);
  }

  updateTenant(id:string, data:any): Observable<any>{
    return this.http.patch(`${this.baseUrl}/${id}`,data);
  }

  softDeleteTenant(id:string):Observable<any>{
    return this.http.delete(`${this.baseUrl}/${id}`);
  }

  hardDeleteTenant(id:string):Observable<any>{
    return this.http.delete(`${this.baseUrl}/${id}/hard`)
  }
}
