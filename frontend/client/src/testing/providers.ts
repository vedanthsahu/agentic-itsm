import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { provideNoopAnimations } from '@angular/platform-browser/animations';
import { provideRouter } from '@angular/router';
import { Socket } from 'ngx-socket-io';
import { ConfirmationService, MessageService } from 'primeng/api';
import { DialogService, DynamicDialogConfig, DynamicDialogRef } from 'primeng/dynamicdialog';

/** What the app provides at start-up, without real HTTP requests or socket connections. */
export const testProviders = [
  provideHttpClient(),
  provideHttpClientTesting(),
  provideNoopAnimations(),
  provideRouter([]),
  MessageService,
  ConfirmationService,
  DialogService,
  DynamicDialogRef,
  { provide: DynamicDialogConfig, useValue: { data: { buttons: [{}, {}] } } },
  { provide: Socket, useValue: {} },
];
