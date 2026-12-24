import { Injectable } from '@angular/core';
import {
  HttpRequest,
  HttpHandler,
  HttpEvent,
  HttpInterceptor,
} from '@angular/common/http';
import { Observable } from 'rxjs';

@Injectable()
export class AuthInterceptor implements HttpInterceptor {
  constructor() {}
  intercept(
    req: HttpRequest<unknown>,
    next: HttpHandler
  ): Observable<HttpEvent<unknown>> {
    // Inject the current `AuthService` and use it to get an authentication token:
    const accessToken: string = localStorage.getItem('access_token') || '';
    // Clone the request to add the authentication header.
    if (true) {
      const newReq = req.clone({
        headers: req.headers.append('Authorization', `Bearer ${accessToken}`),
      });
      return next.handle(newReq);
    }

    return next.handle(req);
  }
}
