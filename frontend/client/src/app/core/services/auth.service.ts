import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Router } from '@angular/router';
import { BehaviorSubject, catchError, finalize, firstValueFrom, map, Observable, of, shareReplay, tap, throwError, timeout } from 'rxjs';
import { environment } from '../../../environments/environment';
import { LoginResponse, User } from '../models/loginResponse.interface';

/**
 * Knows who is logged in. The login itself is in cookies that scripts cannot read, so the server is asked who it is.
 * Nothing is kept in browser storage.
 */
@Injectable({
  providedIn: 'root',
})
export class AuthService {
  private baseUrl = `${environment.nodeApiUrl}/auth`;
  private currentUserSubject = new BehaviorSubject<User | null>(null);
  private refreshing$?: Observable<boolean>;
  public currentUser$ = this.currentUserSubject.asObservable();
  public loggedIn$ = this.currentUser$.pipe(map((user) => !!user));

  constructor(private http: HttpClient, private readonly router: Router) {}

  /** Runs before the first page opens. Without an answer the visitor sees the login page. */
  async restore(): Promise<void> {
    // Earlier versions stored these
    for (const key of ['access_token', 'user', 'permissions']) localStorage.removeItem(key);
    const request = this.http.get<{ user: User }>(`${this.baseUrl}/me`).pipe(timeout(10_000), catchError(() => of(null)));
    this.currentUserSubject.next((await firstValueFrom(request))?.user ?? null);
  }

  isAuthenticated(): boolean {
    return !!this.currentUserSubject.value;
  }

  getUser(): User | null {
    return this.currentUserSubject.value;
  }

  /** Shows a changed profile without asking the server again. */
  changeUser(changes: Partial<User>) {
    const user = this.getUser();
    if (user) this.currentUserSubject.next({ ...user, ...changes });
  }

  login(data: { loginId: string; password: string }) {
    return this.http
      .post<LoginResponse>(`${this.baseUrl}/login`, data)
      .pipe(tap(({ user }) => this.currentUserSubject.next(user)));
  }

  /**
   * Continues the session after the short-lived login has expired. Requests that fail together share one attempt.
   * Answers false when the session is over, and fails when the server could not be asked.
   */
  refresh(): Observable<boolean> {
    this.refreshing$ ??= this.http.post<{ user: User }>(`${this.baseUrl}/refresh`, {}).pipe(
      tap(({ user }) => this.currentUserSubject.next(user)),
      map(() => true),
      catchError((error) => (error.status === 401 ? of(false) : throwError(() => error))),
      finalize(() => (this.refreshing$ = undefined)),
      shareReplay(1),
    );
    return this.refreshing$;
  }

  /** For voice, whose connection does not say why it was refused. Renews the login, or opens the login page if it is over. */
  checkLogin(): void {
    this.http.get(`${this.baseUrl}/me`).subscribe({ error: () => null });
  }

  /** Whether people may create their own account, and in which tenants. */
  signUpOptions(): Observable<{ open: boolean; tenants: { tenant_id: string; tenant_name: string }[] }> {
    return this.http.get<any>(`${this.baseUrl}/sign-up`);
  }

  profile(): Observable<{ tenant_name: string; roles: string[] }> {
    return this.http.get<any>(`${this.baseUrl}/profile`);
  }

  /** Everyone may change their own name. */
  changeProfile(name: { first_name: string; last_name: string }): Observable<unknown> {
    return this.http
      .patch<{ first_name: string; last_name: string }>(`${this.baseUrl}/profile`, name)
      .pipe(tap((saved) => this.changeUser(saved)));
  }

  register(data: any): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/register`, data);
  }

  forgotPassword(data: any): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/forgot-password`, data);
  }

  resetPassword(data: any): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/reset-password`, { ...data, otp: String(data.otp) });
  }

  /** Only the server can end the login. If it cannot be reached, the person is still logged in and must know that. */
  logout(): void {
    this.http.post(`${this.baseUrl}/logout`, {}).subscribe({
      next: () => this.sessionEnded(),
      error: () => alert('You are still logged in, because the server did not answer. Please try again.'),
    });
  }

  /** Goes to the login page, unless nobody was logged in. */
  sessionEnded() {
    if (!this.isAuthenticated()) return;
    this.currentUserSubject.next(null);
    this.router.navigate(['/auth/login']);
  }
}
