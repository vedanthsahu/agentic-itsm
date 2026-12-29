import { HTTP_INTERCEPTORS, HttpClient, provideHttpClient, withInterceptorsFromDi } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { environment } from '../../../environments/environment';
import { AuthService } from '../services/auth.service';
import { AuthInterceptor } from './auth.interceptor';

const api = environment.nodeApiUrl;
const user: any = { user_email: 'ann@example.com', permissions: ['new_chat'] };

describe('login in the web client', () => {
  let http: HttpClient;
  let server: HttpTestingController;
  let auth: AuthService;
  let navigate: jasmine.Spy;

  const answer = (path: string, body: any, status = 200) =>
    server.expectOne(api + path).flush(body, { status, statusText: String(status) });
  const login = () => {
    auth.login({ loginId: 'ann', password: 'x' }).subscribe();
    answer('/auth/login', { message: '', user });
  };

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptorsFromDi()),
        provideHttpClientTesting(),
        { provide: HTTP_INTERCEPTORS, useClass: AuthInterceptor, multi: true },
      ],
    });
    http = TestBed.inject(HttpClient);
    server = TestBed.inject(HttpTestingController);
    auth = TestBed.inject(AuthService);
    navigate = spyOn(TestBed.inject(Router), 'navigate').and.resolveTo(true);
  });

  afterEach(() => server.verify());

  it('keeps nothing about the login in browser storage and removes what older versions stored', async () => {
    for (const key of ['access_token', 'user', 'permissions']) localStorage.setItem(key, 'old');
    const restored = auth.restore();
    answer('/auth/me', { user });
    await restored;
    expect(auth.getUser()).toEqual(user);
    login();
    expect(localStorage.length + sessionStorage.length).toBe(0);
  });

  it('continues the session after a reload', async () => {
    const restored = auth.restore();
    answer('/auth/me', {}, 401);
    answer('/auth/refresh', { user });
    answer('/auth/me', { user });
    await restored;
    expect(auth.isAuthenticated()).toBeTrue();
  });

  it('leaves a visitor without a login on the page they opened', async () => {
    const restored = auth.restore();
    answer('/auth/me', {}, 401);
    answer('/auth/refresh', {}, 401);
    await restored;
    expect(auth.isAuthenticated()).toBeFalse();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('continues the session once for requests that fail together, and repeats them', () => {
    login();
    const results: any[] = [];
    http.get(`${api}/users`).subscribe((result) => results.push(result));
    http.get(`${api}/role`).subscribe((result) => results.push(result));
    answer('/users', {}, 401);
    answer('/role', {}, 401);
    answer('/auth/refresh', { user });
    answer('/users', 'users');
    answer('/role', 'roles');
    expect(results).toEqual(['users', 'roles']);

    http.get(`${api}/users`).subscribe();
    answer('/users', {}, 401);
    answer('/auth/refresh', { user });
    answer('/users', []);
  });

  it('goes to the login page when the session is over', () => {
    login();
    let status = 0;
    http.get(`${api}/users`).subscribe({ error: (error) => (status = error.status) });
    answer('/users', {}, 401);
    answer('/auth/refresh', {}, 401);
    expect(status).toBe(401);
    expect(auth.isAuthenticated()).toBeFalse();
    expect(navigate).toHaveBeenCalledOnceWith(['/auth/login']);
  });

  it('keeps the person logged in when the server fails for a moment', () => {
    login();
    http.get(`${api}/users`).subscribe({ error: () => null });
    answer('/users', {}, 401);
    answer('/auth/refresh', {}, 503);
    expect(auth.isAuthenticated()).toBeTrue();
  });

  it('continues the session for the AI API too', () => {
    login();
    const ask = () => server.expectOne(`${environment.apiUrl}/ask`);
    let result: any;
    http.post(`${environment.apiUrl}/ask`, { question: 'q' }).subscribe((body) => (result = body));
    ask().flush({}, { status: 401, statusText: '' });
    answer('/auth/refresh', { user });
    ask().flush('answer');
    expect(result).toBe('answer');
  });

  it('renews or ends the login when a page asks for a check', () => {
    login();
    auth.checkLogin();
    answer('/auth/me', {}, 401);
    answer('/auth/refresh', { user });
    answer('/auth/me', { user });
    expect(auth.isAuthenticated()).toBeTrue();

    auth.checkLogin();
    answer('/auth/me', {}, 503);
    expect(auth.isAuthenticated()).toBeTrue();

    auth.checkLogin();
    answer('/auth/me', {}, 401);
    answer('/auth/refresh', {}, 401);
    expect(navigate).toHaveBeenCalledOnceWith(['/auth/login']);
  });

  it('does not repeat a wrong password', () => {
    auth.login({ loginId: 'ann', password: 'wrong' }).subscribe({ error: () => null });
    answer('/auth/login', {}, 401);
  });

  it('logs out only when the server confirms it', () => {
    login();
    const alert = spyOn(window, 'alert');
    auth.logout();
    answer('/auth/logout', {}, 503);
    expect(auth.isAuthenticated()).toBeTrue();
    expect(alert).toHaveBeenCalled();
    auth.logout();
    answer('/auth/logout', {});
    expect(auth.isAuthenticated()).toBeFalse();
  });
});
