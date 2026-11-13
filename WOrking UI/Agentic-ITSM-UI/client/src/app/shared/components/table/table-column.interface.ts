export interface TableColumn {
  field: string;
  header: string;
  type: TableColumnType;
  required?: boolean;
}

export type TableColumnType =
  | 'date'
  | 'image'
  | 'url'
  | 'string'
  | 'status'
  | 'number'
  | 'boolean'
  | 'unknown';
