import { ChangeDetectionStrategy, Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';


export interface FeedbackEvent {
  show: boolean;
  question: string;
  options: string[];
  isOptional: boolean;
  selectedOption: string | null;
  selectedOptionIndex: number | null;
  comment: string
}

@Component({
  selector: 'app-feedback',
  standalone: true,
  templateUrl: './feedback.component.html',
  styleUrls: ['./feedback.component.scss'],
  imports: [CommonModule, FormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush
})
export class FeedbackComponent {
  @Input() show = false;
  @Input() question = '';
  @Input() options: string[] = [];
  @Input() isOptional = false;
  @Input() otherQuestions = ''

  @Output() onOpenEvent = new EventEmitter<boolean>();
  @Output() onCloseEvent = new EventEmitter<boolean>();
  @Output() onFeedbackSubmitEvent = new EventEmitter<FeedbackEvent>();

  _isOthers: boolean = false
  _comment: string = ''
  _selectedOptions: string | null = null
  _selectedOptionIndex: number | null = null

  constructor() { }


  open() {
    this.show = true;
    this.onOpenEvent.emit(true);
  }

  onClose() {
    // this.show = false;
    this._isOthers = false;
    this._comment = '';
    this._selectedOptions = null;
    this._selectedOptionIndex = null
    this.onCloseEvent.emit(true);
  }


  onSelectOption(selectedOption: string, index: number) {
    this._selectedOptions = selectedOption
    this._selectedOptionIndex = index

    if (index === (this.options.length - 1) && !this._isOthers) {
      this._isOthers = true
      this.question = this.otherQuestions
      return;
    }
    this.onFeedbackSubmitEvent.emit({ ...this.getFeedbackState() })
    this.onClose()
  }

  onSubmitFeedback() {
    this.onFeedbackSubmitEvent.emit({ ...this.getFeedbackState() })
    this.onClose()
  }


  private getFeedbackState(): FeedbackEvent {
    return {
      show: this.show,
      question: this.question,
      options: this.options,
      isOptional: this.isOptional,
      comment: this._comment,
      selectedOption: this._selectedOptions,
      selectedOptionIndex: this._selectedOptionIndex,
    };
  }

  trackByFn(index: number, item: string): string {
    return item;
  }
}
