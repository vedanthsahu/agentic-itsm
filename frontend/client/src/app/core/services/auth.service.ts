import { HttpClient } from '@angular/common/http';
import { Injectable, signal } from '@angular/core';
import { Router } from '@angular/router';
import { BehaviorSubject, catchError, filter, Observable, take, tap, throwError } from 'rxjs';
import { environment } from '../../../environments/environment';
import { LoginResponse, User } from '../models/loginResponse.interface';

@Injectable({
  providedIn: 'root',
})
export class AuthService {
  userLoggedIn = new BehaviorSubject<boolean>(false);
  private user = signal<any>(null);
  private baseUrl= `${environment.nodeApiUrl}`;
  private loadingSubject = new BehaviorSubject<boolean>(false);

  public loading$ = this.loadingSubject.asObservable();
  private currentUserSubject = new BehaviorSubject<User | null>(null);
  public currentUser$ = this.currentUserSubject.asObservable()

  constructor(private http: HttpClient, private readonly router: Router) {}

  loadUserData() {
    const storedUser = localStorage.getItem('user');
    if (storedUser) {
      try {
        const user: User = JSON.parse(storedUser);
        this.currentUserSubject.next(user);
      } catch (e) {
        console.error('Invalid user JSON in localStorage');
      }
    }
  }


  isAuthenticated(): boolean {
    const accessToken = localStorage.getItem('access_token');
    if (accessToken) {
      return true;
    } else {
      return false;
    }
  }

  setUser(userData:any){
    this.user.set(userData);
  }

  getUser(){
    if(!this.user()){
      let userData =  JSON.parse(localStorage.getItem('user') as any);
      this.user.set(userData);
      return this.user()
    }
     return this.user()
  }

  login(data: any) {
    return this.http.post<LoginResponse>(`${this.baseUrl}/auth/login`, data).pipe(
      filter((res) => !!res.access_token ),
      tap((res) => {
        this.currentUserSubject.next(res.user)
      })
    )
  }

  register(data: any): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/auth/register`, data);
  }

  forgotPassword(data: any): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/auth/forgot-password`, data);
  }

  resetPassword(data: any): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/auth/reset-password`, { ...data, otp: String(data.otp) });
  }

  logout(): void {
    this.userLoggedIn.next(false);
    localStorage.clear();
    this.router.navigate(['/auth/login']);
  }

  setLoading(loading: boolean) {
    this.loadingSubject.next(loading);
  }

  getLoading() {
    this.loading$.subscribe((res) => {
      return res;
    });
  }

  // Session storage methods
  setSessionItem(key: string, value: any): void {
    sessionStorage.setItem(key, JSON.stringify(value));
  }

  ssoLogin() {
    return this.http.get<{ssoRedirectUrl: string}>(`${this.baseUrl}/auth/sso-login`).pipe(
      filter((res) => !!res?.ssoRedirectUrl),
      tap((res) => {
        window.location.href = res.ssoRedirectUrl
      })
    )
  }

  ssoSuccess(token: string) {
    return this.http.post<LoginResponse>(`${this.baseUrl}/auth/sso-success`, {token}).pipe(
      filter((res) => !!res.access_token ),
      tap((res) => {
        this.currentUserSubject.next(res.user)
        this.setUser(res)
        localStorage.setItem('user', JSON.stringify(res.user));
        localStorage.setItem('permissions', JSON.stringify(res.user.permissions));
        localStorage.setItem('access_token',res.access_token);
        this.userLoggedIn.next(true)
        this.router.navigate(['/dashboard']);
      }),
      catchError((err) => {
        alert(err.error.message);
        return throwError(() => err);
      })
    )
  }
}
