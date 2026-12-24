import { Observable } from 'rxjs';

export interface DialogFormField {
  isEditor?: boolean;
  field: string;
  label: string;
  type: 'dropdown' | 'text' | 'calendar' | 'textarea' | 'number' | 'radio' | 'file' | 'multiselect';
  options?: any[];
  optionsLoader?: () => Observable<any[]> | Promise<any[]>;
  optionLabel?: string;
  options$?: Observable<any[]>;
  optionValue?: string;
  placeholder?: string;
  required?: boolean;
  disabled?: boolean;
  span?: number;
  chooseLabel?: string;
  accept?: string;
  maxFileSize?: number;
  radioCategories?: DialogRadioCategory[];
}

export interface DialogRadioCategory {
  label: string;
  value: string | boolean;
}

export interface DialogButton {
  label: string;
  action?: () => any;
}
