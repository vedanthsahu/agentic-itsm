import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { pickFields } from '../../shared/utils/pick-fields';
import { environment } from '../../../environments/environment';

@Injectable({
  providedIn: 'root'
})
export class ModelService {

  private baseurl = `${environment.nodeApiUrl}/models`

  constructor(private http:HttpClient) { }

  getModels():Observable<any>{
    return this.http.get(`${this.baseurl}`);
  }

  addModel(data:any): Observable<any>{
    return this.http.post(`${this.baseurl}`,data);
  }

  getModelById(id:string){
    return this.http.get(`${this.baseurl}/${id}`);
  }

  updateModel(id:string, data:any): Observable<any>{
    return this.http.patch(`${this.baseurl}/${id}`, pickFields(data, ['model_name', 'model_version', 'model_source', 'provider', 'pricing']));
  }

  softDeleteModel(id:string):Observable<any>{
    return this.http.delete(`${this.baseurl}/${id}`);
  }

  hardDeleteModel(id:string){
    return this.http.delete(`${this.baseurl}/${id}/hard`);
  }
}
