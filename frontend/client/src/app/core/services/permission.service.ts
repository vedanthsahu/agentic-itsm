import { Injectable } from '@angular/core';
import { pickFields } from '../../shared/utils/pick-fields';
import { environment } from '../../../environments/environment';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

@Injectable({
  providedIn: 'root'
})
export class PermissionService {
  private baseUrl = `${environment.nodeApiUrl}/permissions`;
  constructor(private http:HttpClient) { }

  getPermissions():Observable<any>{
    return this.http.get<any>(`${this.baseUrl}`);
  }

  addPermission(permission:any):Observable<any>{
    return this.http.post(`${this.baseUrl}`, permission); 
  }

  getPermissionById(id:string):Observable<any>{
    return this.http.get<any>(`${this.baseUrl}/${id}`);
  } 

  updatePermission(id:string, data:any):Observable<any>{
    return this.http.patch(`${this.baseUrl}/${id}`, pickFields(data, ['permission_name', 'description', 'type']));
  } 

  deletePermission(id:string):Observable<any>{
    return this.http.delete(`${this.baseUrl}/${id}`);
  } 
}
