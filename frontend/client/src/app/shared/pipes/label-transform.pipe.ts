import { Injectable, Pipe, PipeTransform } from '@angular/core';

@Pipe({
  name: 'labelTransform',
  standalone: true,
})
@Injectable({
  providedIn: 'root',
})
export class LabelTransformPipe implements PipeTransform {
  transform(value: string): string {
    if (!value) return '';

    const parts = value.split('.');
    const lastPart = parts[parts.length - 1];

    return lastPart
      .replace(/([a-z])([A-Z])/g, '$1 $2') // insert space between camelCase
      .replace(/\b\w/g, (char) => char.toUpperCase()); // capitalize first letter of each word
  }
}
