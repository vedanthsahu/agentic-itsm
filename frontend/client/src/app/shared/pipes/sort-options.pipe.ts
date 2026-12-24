import { Pipe, PipeTransform } from '@angular/core';

@Pipe({
  name: 'sortOptions',
  standalone: true,
})
export class SortOptionsPipe implements PipeTransform {
  transform(
    options: any[] | undefined,
    optionLabel: string | undefined,
  ): any[] | undefined {
    if (!options || !optionLabel) return options;
    return [...options].sort((a, b) =>
      a[optionLabel].localeCompare(b[optionLabel]),
    );
  }
}
