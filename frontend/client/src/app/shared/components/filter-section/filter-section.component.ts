import { Component, EventEmitter, Input, OnInit, Output } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
// import { CommonService } from "../../../core/services/common.service";
import { CommonModule } from '@angular/common';
import { MenuModule } from 'primeng/menu';
import { MenuItem } from 'primeng/api';
// import { DownloadService } from "../../services/download.service";
import { saveAs } from 'file-saver';
import * as XLSX from 'xlsx';
import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';
import { DialogModule } from 'primeng/dialog';
import { Router } from '@angular/router';
import { Filter } from './filter.interface';
import {
  distinctUntilChanged,
  distinctUntilKeyChanged,
  Observable,
  startWith,
} from 'rxjs';
import { DropdownModule } from 'primeng/dropdown';
import { CalendarModule } from 'primeng/calendar';
@Component({
  selector: 'app-app-filter',
  standalone: true,
  imports: [
    DialogModule,
    ButtonModule,
    CommonModule,
    MenuModule,
    DropdownModule,
    ReactiveFormsModule,
    CalendarModule,
  ],
  templateUrl: './filter-section.component.html',
  styleUrl: './filter-section.component.scss',
})
export class FilterSectionComponent {
  @Input() hasDateSearchControls = false;
  @Input() canCreate = false;
  @Output() add = new EventEmitter();
  @Output() search = new EventEmitter<Filter>();
  @Output() statusChange = new EventEmitter<string>();

  items: MenuItem[] | undefined;
  selectedRow$: Observable<any[]> | undefined;
  statusOption = [
    { label: 'All', value: 'all' },
    { label: 'Active', value: 'active' },
    { label: 'Archived', value: 'archived' },
  ];
  formGroup: FormGroup;

  constructor() {
    // this.selectedRow$ = this.downloadService.selectedRows$;
    const initialValues = this.getInitialValues();
    this.formGroup = new FormGroup({
      endDate: new FormControl(initialValues.endDate),
      startDate: new FormControl(initialValues.startDate),
      status: new FormControl(initialValues.status),
    });
  }

  getInitialValues(): Filter {
    const lastMonthDate = new Date();
    lastMonthDate.setMonth(lastMonthDate.getMonth() - 1);
    const todayDate = new Date();

    return {
      endDate: todayDate,
      startDate: lastMonthDate,
      status: 'active',
    };
  }

  ngOnInit() {
    // this.items = [
    //   {
    //     label: 'Download as Excel',
    //     icon: 'pi pi-file-excel',
    //     command: () => this.downloadService.exportToExcel(),
    //   },
    //   {
    //     label: 'Download as CSV',
    //     icon: 'pi pi-file',
    //     command: () => this.downloadService.exportToCSV(),
    //   },
    //   {
    //     label: 'Download as PDF',
    //     icon: 'pi pi-file-pdf',
    //     command: () => this.downloadService.exportToPDF(),
    //   },
    // ];

    this.formGroup.valueChanges
      .pipe(
        startWith(this.formGroup.value),
        distinctUntilChanged((prev, current) => {
          return (
            prev.endDate === current.endDate &&
            prev.startDate === current.startDate
          );
        }),
      )
      .subscribe((value) => {
        const formValue: Filter = {
          endDate: value.endDate || '',
          startDate: value.startDate || '',
          status: value.status || 'active',
        } as Filter;
        // this.commonService.setGlobalFilters(formValue);
        this.search.emit(formValue);
      });

    // this.formGroup.valueChanges
    //   .pipe(startWith(this.formGroup.value), distinctUntilKeyChanged('status'))
    //   .subscribe((value) => {
    //     this.commonService.setGlobalFilters({
    //       status: value.status || 'active',
    //     });
    //     this.statusChange.emit(value.status || 'active');
    //   });
  }

  openAddDialog() {
    this.add.emit();
  }

  onClear() {
    const resetValue = {
      endDate: null,
      startDate: null,
      status: 'active',
    };
    this.formGroup.patchValue(resetValue);
    // this.commonService.setGlobalFilters(resetValue);
    this.statusChange.emit('active');
  }
}
