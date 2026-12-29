import { Injectable, Injector } from '@angular/core';
import { HttpErrorResponse, HttpEvent, HttpHandler, HttpInterceptor, HttpRequest } from '@angular/common/http';
import { catchError, Observable, switchMap, throwError } from 'rxjs';
import { environment } from '../../../environments/environment';
import { AuthService } from '../services/auth.service';

/** When the short-lived login has expired, continues the session once and repeats the request. */
@Injectable()
export class AuthInterceptor implements HttpInterceptor {
  // AuthService needs HttpClient, which needs this class, so it is only looked up later
  constructor(private injector: Injector) {}

  intercept(request: HttpRequest<unknown>, next: HttpHandler): Observable<HttpEvent<unknown>> {
    return next.handle(request).pipe(
      catchError((error: HttpErrorResponse) => {
        if (error.status !== 401 || !needsLogin(request.url)) return throwError(() => error);
        const auth = this.injector.get(AuthService);
        return auth.refresh().pipe(
          switchMap((continued) => {
            if (continued) return next.handle(request);
            auth.sessionEnded();
            return throwError(() => error);
          }),
        );
      }),
    );
  }
}

/** For the login steps themselves, 401 means something else, such as a wrong password. */
function needsLogin(url: string) {
  const { apiUrl, nodeApiUrl } = environment;
  if (url.startsWith(`${apiUrl}/`)) return true;
  return url.startsWith(`${nodeApiUrl}/`) && (!url.startsWith(`${nodeApiUrl}/auth/`) || url === `${nodeApiUrl}/auth/me`);
}
