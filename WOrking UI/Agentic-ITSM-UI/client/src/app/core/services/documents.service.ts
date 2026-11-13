import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { catchError, map, Observable, throwError } from 'rxjs';
import { QuestionModel } from '../models/questionModel';
import { environment } from '../../../environments/environment';

@Injectable({
  providedIn: 'root',
})
export class DocumentsService {
  private baseUrl = environment.apiUrl;
  private nodeBaseUrl = environment.nodeApiUrl;
  constructor(private httpClient: HttpClient) {}

  getDocumentsInfo(): Observable<any> {
    const url = this.baseUrl + '/files';
    return this.httpClient.get(url).pipe(
      catchError((e) => throwError(() => e.error.message)),
      map((data: any) => data)
    );
  }

  downloadDocument(fileId: string): Observable<any> {
    const url = `${this.baseUrl}/files/download/${fileId}`;
    return this.httpClient.get(url, {
      responseType: 'blob',
      observe: 'response',
    });
  }

  uploadDocuments(formData: FormData): Observable<any> {
    const url = this.baseUrl + '/upload';
    return this.httpClient.post(url, formData).pipe(
      catchError((e) => throwError(() => e.error.message)),
      map((data: any) => data)
    );
  }

  documentFileCategories(tenantId: string): Observable<any> {
    const url = this.nodeBaseUrl + `/categories/${tenantId}`;
    return this.httpClient.get(url).pipe(
      catchError((e) => throwError(() => e.error.message)),
      map((data: any) => data)
    );
  }

  fetchAnswer(questionModel: QuestionModel): Observable<any> {
    const url = this.baseUrl + '/ask';
    return this.httpClient.post(url, questionModel).pipe(
      catchError((e) => throwError(() => e.error.message)),
      map((data: any) => data)
    );
  }

  // This method should be used for ServiceNow Live ticket creation form
  snowLive(questionModel: QuestionModel): Observable<any> {
    const url = this.baseUrl + '/asksnowlive';
    return this.httpClient.post(url, questionModel).pipe(
      catchError((e) => throwError(() => e.error.message)),
      map((data: any) => data)
    );
  }

  snowOffline(questionModel: QuestionModel): Observable<any> {
    const url = this.baseUrl + '/asksnowoffline';
    return this.httpClient.post(url, questionModel).pipe(
      catchError((e) => throwError(() => e.error.message)),
      map((data: any) => data)
    );
  }

  askMortgage(questionModel: QuestionModel): Observable<any> {
    const url = this.baseUrl + '/ask_graph';
    console.log('Mortgage Question Model:', questionModel);
    return this.httpClient.post(url, questionModel).pipe(
      catchError((e) => throwError(() => e.error.message)),
      map((data: any) => {
        console.log('Mortgage Response Data:', data);
        return data;
      })
    );
  }
  getSnowCategories(): Observable<any> {
    const url = 'https://api.example.com:8443/snow_categories';
    return this.httpClient.get(url).pipe(
      catchError((e) => throwError(() => e.error.message)),
      map((data: any) => data)
    );
  }

  // Old API for ServiceNow ticket creation (leave as-is for reference/other uses)
  createServiceNowTicket(ticketPayload: any): Observable<any> {
    const url = this.baseUrl + '/x_itsm/agentic_itsm_incident_create';
    return this.httpClient.post(url, ticketPayload).pipe(
      catchError((e) => throwError(() => e.error.message)),
      map((data: any) => data)
    );
  }
}
