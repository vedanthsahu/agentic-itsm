import {
  ChangeDetectionStrategy,
  ChangeDetectorRef,
  Component,
  EventEmitter,
  Input,
  OnDestroy,
  OnInit,
  Output,
  TemplateRef,
} from '@angular/core';

import { Subject, Subscription, takeUntil } from 'rxjs';
import { NavigationStart, Router } from '@angular/router';
import { CommonModule } from '@angular/common';
import { TableModule } from 'primeng/table';
import { TooltipModule } from 'primeng/tooltip';
import { SkeletonModule } from 'primeng/skeleton';
import { ButtonModule } from 'primeng/button';
import { CheckboxModule } from 'primeng/checkbox';
import { StyleClassModule } from 'primeng/styleclass';
import { MenuModule } from 'primeng/menu';
import { MenuItem } from 'primeng/api';
import { TableColumn } from './table-column.interface';
import { AVATAR_GRADIENTS } from '../initials/gradient.constant'
import { AuthService } from '../../../core/services/auth.service';
import { InitialsComponent } from '../initials/initials.component';

@Component({
  selector: 'app-table',
  standalone: true,
  imports: [
    CommonModule,
    TableModule,
    CheckboxModule,
    StyleClassModule,
    ButtonModule,
    TooltipModule,
    SkeletonModule,
    MenuModule,
    InitialsComponent,
  ],
  templateUrl: './table.component.html',
  styleUrl: './table.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class TableComponent implements OnInit, OnDestroy {
  @Input() canDelete: boolean = false;
  @Input() canEdit: boolean = false;
  @Input() canSoftDelete: boolean = false;
  @Input() canView: boolean = true;
  @Input() cols: TableColumn[] = [];
  @Input() data: any[] = [];
  @Input() expanded: boolean = false;
  @Input() rowHeight: number = 40;
  @Input() rowsPerPage: number = 10;
  @Input() rowsPerPageOptions: number[] = [10, 25, 50];
  @Input() showActions: boolean = true;
  @Input() showCheckbox: boolean = true;
  @Input() sortField: string = '';
  @Input() sortOrder: 1 | -1 = 1;
  @Output() archiveRow = new EventEmitter();
  @Output() deleteRow = new EventEmitter();
  @Output() editRow = new EventEmitter();
  @Output() unarchiveRow = new EventEmitter();
  @Output() viewRow = new EventEmitter();

  currentPage: number = 1;
  tableData: any[] = [];
  destroy$: Subject<void> = new Subject<void>();
  loading: boolean = true;
  selectedItems: any[] = [];
  selectedRows: any[] = [];
  skeletalTableRows = Array.from({ length: 7 }, () => ({}));
  gradientBackground: string =
    AVATAR_GRADIENTS[Math.floor(Math.random() * AVATAR_GRADIENTS.length)];

  get isActionEnabled(): boolean {
    return (
      (this.canView || this.canEdit || this.canDelete || this.canSoftDelete) &&
      this.showActions
    );
  }

  constructor(
    private authService: AuthService,
    // private downloadService: DownloadService,
    private readonly cdr: ChangeDetectorRef,
    private router: Router,
    private cd: ChangeDetectorRef,
  ) {}

  ngOnInit() {
    this.router.events.pipe(takeUntil(this.destroy$)).subscribe((event) => {
      if (event instanceof NavigationStart) {
        // Clear selection when route changes
        this.clearSelection();
      }
    });
    this.authService.loading$
      .pipe(takeUntil(this.destroy$))
      .subscribe((loading) => {
        this.loading = loading;
        this.cdr.detectChanges();
      });
  }

  ngOnChanges() {
    this.tableData = this.data;
  }

  onEdit(row: any, index: number) {
    this.editRow.emit({ row, index });
  }

  onView(row: any, index: number) {
    this.viewRow.emit({ row, index });
  }

  onArchive(row: any, index: number) {
    this.archiveRow.emit({ row, index });
  }

  onDelete(row: any, index: number) {
    this.deleteRow.emit({ row, index });
  }

  onUnarchive(row: any, index: number): void {
    this.unarchiveRow.emit({ row, index });
  }

  onRowSelect() {
    // this.downloadService.setSelectedRows(this.selectedRows);
    // this.downloadService.setColumns(this.cols);
  }

  onPageChange(event: any) {
    this.currentPage = event.page + 1;
  }

  onfilterChange(event: any) {}

  typeOfObject(data: any) {
    return typeof data === 'object';
  }

  getCellStyle(colType: string) {
    if (colType === 'number') {
      return { 'padding-right': '5rem', 'text-align': 'right' };
    }
    return {};
  }

  getStatusClass(status: string) {
    if (status != null) {
      const normalizedStatus = status.toLowerCase();

      switch (normalizedStatus) {
        case 'completed':
        case 'done':
          return 'border-limeCompleted px-4  text-limeCompleted';
        case 'session recorded':
        case 'selected':
          return 'border-limeSessionRecorded px-2 text-limeSessionRecorded';
        case 'deck created':
          return 'border-limeDeckCreated px-2 text-limeDeckCreated';
        case 'in progress':
          return 'border-limeInProgress px-4 text-limeInProgress';
        case 'pending':
          return 'border-limePending px-4 text-limePending';
        case 'blocked':
          return 'border-limeBlocked px-4 text-limeBlocked';
        case 'not required':
          return 'border-limeNotRequired px-4 text-limeNotRequired';
        case 'planned':
          return 'border-limePlanned px-2 text-limePlanned';
        case 'reverted':
          return 'border-limeReverted px-4 text-limeReverted';
        default:
          return 'border-limeDefault px-4 text-limeDefault';
      }
    } else {
      return;
    }
  }

  getTooltipClass(content: string): string {
    return content?.length > 50 ? 'p-tooltip-large' : '';
  }

  isURL(value: string): boolean {
    const urlPattern = new RegExp(
      '^(https?:\\/\\/)?' + // Protocol
        '((([a-zA-Z\\d](([a-zA-Z\\d-]*[a-zA-Z\\d])?))\\.)+[a-zA-Z]{2,}|' + // Domain name
        '((\\d{1,3}\\.){3}\\d{1,3}))' + // OR IP
        '(\\:\\d+)?(\\/[-a-zA-Z\\d%_.~+]*)*' + // Port and path
        '(\\?[;&a-zA-Z\\d%_.~+=-]*)?' + // Query string
        '(\\#[-a-zA-Z\\d_]*)?$',
      'i',
    );
    return !!value && urlPattern.test(value);
  }

  getTooltipValue(value: string): string {
    return value && value.length > 30 ? value : '';
  }

  clearSelection() {
    this.selectedRows = [];
    // this.downloadService.setSelectedRows([]);
    // this.downloadService.setColumns([]);
  }

  ngOnDestroy() {
    this.destroy$.next(undefined);
    this.destroy$.complete();
  }
}
