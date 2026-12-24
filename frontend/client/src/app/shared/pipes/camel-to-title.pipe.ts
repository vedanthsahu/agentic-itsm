import { Injectable, Pipe, PipeTransform } from '@angular/core';

@Pipe({
  name: 'camelToTitle',
  standalone: true,
})
@Injectable({
  providedIn: 'root',
})
export class CamelToTitlePipe implements PipeTransform {
  transform(value: string, ...args: unknown[]): string {
    return value
      .replace(/([A-Z])/g, ' $1')
      .replace(/^./, (str) => str.toUpperCase())
      .trim();
  }
}
