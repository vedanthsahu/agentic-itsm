import { Component, ElementRef, ViewChild } from '@angular/core';
import { HeaderComponent } from '../../core/components/header/header.component';
import { DocumentsService } from '../../core/services/documents.service';
import { AuthService } from '../../core/services/auth.service';
import { QuestionModel } from '../../core/models/questionModel';
import { DividerModule } from 'primeng/divider';
import { CommonModule } from '@angular/common';
import { SkeletonModule } from 'primeng/skeleton';
import { FormsModule } from '@angular/forms';
import { InputTextModule } from 'primeng/inputtext';
import { ButtonModule } from 'primeng/button';
import { Router } from '@angular/router';
import { DialogModule } from 'primeng/dialog';
import { DropdownModule } from 'primeng/dropdown';

@Component({
  selector: 'app-servicenow',
  standalone: true,
  imports: [
    DividerModule,
    CommonModule,
    SkeletonModule,
    FormsModule,
    InputTextModule,
    ButtonModule,
    HeaderComponent,
    DialogModule,
    DropdownModule,
  ],
  templateUrl: './servicenow.component.html',
  styleUrl: './servicenow.component.scss',
})
export class ServicenowComponent {
  title: string = '';
  isLoading: boolean = false;
  isDynamicLoading: boolean = false;
  sessionId: string = '';
  user: any;
  categories: any[] = [];
  subcategories: any[] = [];
  filteredSubcategories: any[] = [];

  @ViewChild('chatContainer') chatContainer?: ElementRef;

  // flags to control cancel / close behavior
  private ticketCancelled = false;
  private ticketJustSubmitted = false;

  ngAfterViewChecked() {
    this.scrollToBottom();
  }

  isTyping: boolean = false;
  userInput = '';
  messages: { from: 'user' | 'bot'; text: string }[] = [
    { from: 'bot', text: 'Hello! How can I assist you today?' },
  ];

  // Form Workflow State
  ticketCreateActive: boolean = false;
  ticketForm: any = {
    caller_id: '',
    short_description: '',
    description: '',
    category: '',
    subcategory: ''
  };
  ticketFormError = '';

  constructor(
    private documentsService: DocumentsService,
    private readonly authService: AuthService,
    private readonly router: Router,
  ) { }

  ngOnInit(): void {
    this.title = this.router.url?.includes('live')
      ? '🧰 ServiceNow Live AI Agent'
      : '🧰 ServiceNow Offline AI Agent';
    const userData = JSON.parse(localStorage.getItem('user') || '{}');
    this.user = userData;
    this.fetchCategories();
  }

  fetchCategories() {
    this.documentsService.getSnowCategories().subscribe(
      (res: any) => {
        if (res.snow_categories) {
          const categoriesObj = res.snow_categories;

          // Build the categories array for the dropdown
          this.categories = Object.keys(categoriesObj)
            .filter(key => key !== 'name')
            .map(key => {
              const category = categoriesObj[key];
              return {
                label: category.label || key,
                value: category.label || key
              };
            });

          // Build the subcategories array for the dropdown
          this.subcategories = [];
          Object.keys(categoriesObj).forEach(key => {
            if (key !== 'name') {
              const category = categoriesObj[key];
              const categoryLabel = category.label || key;
              const subs = category.subcategories || [];
              subs.forEach((sub: any) => {
                const label =
                  typeof sub === 'string'
                    ? sub
                    : (sub.value || sub.key || JSON.stringify(sub));
                const value =
                  typeof sub === 'string'
                    ? sub
                    : (sub.value || sub.key || JSON.stringify(sub));
                this.subcategories.push({
                  label: label,   // For display in the dropdown
                  value: value,   // For model binding
                  category: categoryLabel
                });
              });
            }
          });
        }
      },
      (err: any) => {
        console.error('Failed to fetch categories', err);
      }
    );
  }

  onCategoryChange() {
    this.filteredSubcategories = this.subcategories.filter(
      (sub: any) => sub.category === this.ticketForm.category
    );
    this.ticketForm.subcategory = '';
  }

  private scrollToBottom(): void {
    if (this.chatContainer) {
      const container = this.chatContainer?.nativeElement;
      if (container) {
        container.scrollTop = container.scrollHeight;
      }
    }
  }

  fetchAnswer() {
    const input = this.userInput.trim();
    if (!input) return;

    const questionObj: QuestionModel = {
      question: input,
      session_id: this.user.session_id,
      user_email: this.user.user_email,
      is_new_chat: this.messages.length === 1,
      ticket_create: false // Always default to false for regular requests
    };

    this.messages.push({ from: 'user', text: input });
    const observeFunc = this.router.url?.includes('live')
      ? this.documentsService.snowLive(questionObj)
      : this.documentsService.snowOffline(questionObj);

    observeFunc.subscribe((response) => {
      const responseObj: any = response;

      // Show Form popup if bot asks for contact name or ID
     /* if (
        typeof responseObj.answer === 'string' &&
        responseObj.answer.toLowerCase().includes('please share your contact name or id')
      ) {
        this.ticketCancelled = false;      // reset cancel flag
        this.ticketJustSubmitted = false;  // dialog is fresh
        this.ticketCreateActive = true;
        this.isTyping = false;
        this.messages.push({
          from: 'bot',
          text: 'Please fill in the details below to create a ServiceNow ticket.'
        });
        return;
      } */

      // Future backend-driven form display
      if (responseObj.ticket_create === true) {
        this.ticketCancelled = false;
        this.ticketJustSubmitted = false;
        this.ticketCreateActive = true;
        this.isTyping = false;
        this.messages.push({
          from: 'bot',
          text: 'Please fill in the details below to create a ServiceNow ticket.'
        });
        return;
      }

      let answer: string = '';
      if (responseObj.answer == 'None' && responseObj.message) {
        answer = responseObj.message;
      } else {
        answer = responseObj.answer ?? 'No answer';
      }
      this.isTyping = false;
      this.messages.push({ from: 'bot', text: answer });
    });
  }

  sendMessage() {
    const input = this.userInput.trim();
    if (!input) return;
    this.isTyping = true;
    this.fetchAnswer();
    this.userInput = '';
  }

  submitTicketForm() {
    this.ticketFormError = '';

    if (
      !this.ticketForm.caller_id ||
      !this.ticketForm.short_description ||
      !this.ticketForm.description ||
      !this.ticketForm.category ||
      !this.ticketForm.subcategory
    ) {
      this.ticketFormError = 'All fields are required.';
      return;
    }

    const questionPayload =
      `{ "short_description": "${this.ticketForm.short_description}", ` +
      `"description": "${this.ticketForm.description}", ` +
      `"category": "${this.ticketForm.category}", ` +
      `"caller_id": "${this.ticketForm.caller_id}", ` +
      `"subcategory": "${this.ticketForm.subcategory}" }`;

    const questionObj: QuestionModel = {
      question: questionPayload,
      session_id: this.user.session_id,
      user_email: this.user.user_email,
      is_new_chat: false,
      ticket_create: true
    };

    this.isLoading = true;
    this.documentsService.snowLive(questionObj).subscribe(
      (res: any) => {
        this.isLoading = false;

        // always close the popup on submit
        this.ticketCreateActive = false;

        // mark this as a normal submit (not a cancel)
        this.ticketJustSubmitted = true;
        this.ticketCancelled = false;

        // clear the form
        this.ticketForm = {
          caller_id: '',
          short_description: '',
          description: '',
          category: '',
          subcategory: ''
        };

        // show whatever backend sent (whether success card or follow‑up question)
        this.messages.push({ from: 'bot', text: res.answer });
      },
      (err: any) => {
        this.isLoading = false;
        this.ticketFormError = 'Failed to create the ticket. Please try again.';
      }
    );
  }

  // called by Cancel button
  cancelTicketForm() {
    if (this.ticketCancelled) return; // Prevent multiple messages
    this.ticketCancelled = true;
    this.ticketJustSubmitted = false;

    this.ticketCreateActive = false;
    this.ticketForm = {
      caller_id: '',
      short_description: '',
      description: '',
      category: '',
      subcategory: ''
    };
    this.messages.push({ from: 'bot', text: 'Ticket creation cancelled.' });
  }

  // hook for p-dialog (onHide) so X icon / ESC also behave as cancel
  onTicketDialogHide() {
    // If dialog just closed due to a successful submit, do nothing.
    if (this.ticketJustSubmitted) {
      this.ticketJustSubmitted = false; // reset for the next open
      return;
    }
    // Otherwise treat it as cancel (X, ESC, etc.)
    this.cancelTicketForm();
  }
}
