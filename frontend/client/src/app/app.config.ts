import { APP_INITIALIZER, ApplicationConfig, provideZoneChangeDetection } from '@angular/core';
import { provideRouter } from '@angular/router';
import { routes } from './app.routes';
import { provideAnimations } from '@angular/platform-browser/animations';
import {
  provideHttpClient,
  withInterceptorsFromDi,
  HTTP_INTERCEPTORS,
} from '@angular/common/http';
import { AuthInterceptor } from './core/interceptors/auth.interceptor';
import { AuthService } from './core/services/auth.service';
import { MessageService } from 'primeng/api';
import { importProvidersFrom } from '@angular/core';
import { ToastModule } from 'primeng/toast';
import { SocketIoModule, SocketIoConfig } from 'ngx-socket-io';
import { environment } from '../environments/environment';

const config: SocketIoConfig = {
  url: '/',
  options: {
    path: `${environment.apiUrl}/socket.io`,
    autoConnect: false,
    transports: ['websocket'],
  }
};

export const appConfig: ApplicationConfig = {
  providers: [
    provideZoneChangeDetection({ eventCoalescing: true }),
    provideRouter(routes),
    provideAnimations(),
    provideHttpClient(withInterceptorsFromDi()),
    importProvidersFrom(ToastModule),
    importProvidersFrom(SocketIoModule.forRoot(config)),
    MessageService,
    { provide: HTTP_INTERCEPTORS, useClass: AuthInterceptor, multi: true },
    // Pages open after the server has said who is logged in
    { provide: APP_INITIALIZER, useFactory: (auth: AuthService) => () => auth.restore(), deps: [AuthService], multi: true },
  ],
};
