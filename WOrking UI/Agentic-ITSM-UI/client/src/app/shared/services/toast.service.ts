import { Injectable } from '@angular/core';
import { MessageService } from 'primeng/api';

@Injectable({
  providedIn: 'root',
})
export class ToastService {
  constructor(private messageService: MessageService) {}

  error(msg: string) {
    this.messageService.add({
      severity: 'error',
      summary: 'Error',
      detail: msg,
      life: 5000,
    });
  }

  warn(msg: string) {
    this.messageService.add({
      severity: 'warn',
      summary: 'Warning',
      detail: msg,
      life: 5000,
    });
  }

  success(msg: string) {
    this.messageService.add({
      severity: 'success',
      summary: 'Successful',
      detail: msg,
      life: 5000,
    });
  }
}
