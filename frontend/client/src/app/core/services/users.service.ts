import { Injectable } from '@angular/core';
import { pickFields } from '../../shared/utils/pick-fields';
import { environment } from '../../../environments/environment';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

@Injectable({
  providedIn: 'root'
})
export class UsersService {

  private baseUrl = `${environment.nodeApiUrl}/users`;

  constructor(private http: HttpClient) { }

  getUsers():Observable<any>{
    return this.http.get<any>(`${this.baseUrl}`);
  } 

  addUser(user:any):Observable<any>{
    return this.http.post(`${this.baseUrl}`, user); 
  }

  getUserById(email:string):Observable<any>{
    return this.http.get<any>(`${this.baseUrl}/${email}`);
  }

  updateUser(email:string, data:any):Observable<any>{
    return this.http.patch(`${this.baseUrl}/${email}`, pickFields(data, ['first_name', 'last_name', 'roles', 'is_active']));
  } 

  deleteUser(email:string):Observable<any>{
    return this.http.delete(`${this.baseUrl}/${email}`);
  }
}
