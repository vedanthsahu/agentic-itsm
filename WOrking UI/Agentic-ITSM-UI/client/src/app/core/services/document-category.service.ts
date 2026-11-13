import { Injectable } from '@angular/core';
import { environment } from '../../../environments/environment';
import { Observable } from 'rxjs';
import { HttpClient } from '@angular/common/http';

@Injectable({
  providedIn: 'root'
})
export class DocumentCategoryService {
  private baseUrl = `${environment.nodeApiUrl}/categories`;

  constructor(private http: HttpClient) { }

  getCategories(tenantId: string) {
    return this.http.get(`${this.baseUrl}/${tenantId}`);
  }

  addCategory(tenantId: string, newCategory: Object) :Observable<any> {
    return this.http.post(`${this.baseUrl}/${tenantId}`,  newCategory );  
  }

  editCategory(tenantId: string, oldCategory: string, newCategory: Object): Observable<any> {
    return this.http.patch(`${this.baseUrl}/${tenantId}/${oldCategory}`, { newCategory });
  }

  deleteCategory(tenantId: string, category: string): Observable<any> {
    return this.http.delete(`${this.baseUrl}/${tenantId}/${category}`);
  }
}
