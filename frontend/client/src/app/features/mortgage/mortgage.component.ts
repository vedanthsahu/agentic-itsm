import { Component, ElementRef, ViewChild } from '@angular/core';
import { AuthService } from '../../core/services/auth.service';
import { DocumentsService } from '../../core/services/documents.service';
import { QuestionModel } from '../../core/models/questionModel';
import { CommonModule } from '@angular/common';
import { HeaderComponent } from '../../core/components/header/header.component';
import { FormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { SkeletonModule } from 'primeng/skeleton';
import { InputTextModule } from 'primeng/inputtext';
import { DividerModule } from 'primeng/divider';
import { Message } from '../../shared/interfaces/message.interface';
import { FeedbackComponent, FeedbackEvent } from '../../shared/components/feedback/feedback.component';
import { FeedbackDislikedOptions, FeedbackDisLikedQuestion, FeedbackLikedOptions, FeedbackLikedQuestion } from '../../shared/constants/feedback.constant';
import { AI_MODEL } from '../../shared/enums/model.enum';
import { FeedbackPayload, FeedbackService } from '../../core/services/feedback.service';
import { take } from 'rxjs';

@Component({
  selector: 'app-mortgage',
  standalone: true,
  imports: [
    CommonModule,
    HeaderComponent,
    FormsModule,
    DividerModule,
    CommonModule,
    SkeletonModule,
    FormsModule,
    InputTextModule,
    ButtonModule,
    HeaderComponent,
    FeedbackComponent
  ],
  templateUrl: './mortgage.component.html',
  styleUrl: './mortgage.component.scss',
})
export class MortgageComponent {
  isLoading: boolean = false;
  isDynamicLoading: boolean = false;
  sessionId: string = '';
  userData!: any;
  user: any;
  feedbackLikedQuestion = FeedbackLikedQuestion
  feedbackLikedOptions = FeedbackLikedOptions
  feedbackDisLikedQuestion = FeedbackDisLikedQuestion
  feedbackDislikedOptions = FeedbackDislikedOptions
  // showFeedback = false
  question = '';
  options: string[] = []


  @ViewChild('chatContainer') chatContainer?: ElementRef;

  ngAfterViewChecked() {
    this.scrollToBottom();
  }

  isTyping: boolean = false;
  userInput = '';
  messages: Message[] = [
    { from: 'bot', text: 'Hello! How can I assist you today?' , showPopup: false},
  ];

  constructor(
    private documentsService: DocumentsService,
    private readonly authService: AuthService,
    private readonly feedbackService: FeedbackService
  ) { }

  ngOnInit(): void {
    const userData = JSON.parse(localStorage.getItem('user') || '{}');
    this.user = userData;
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
      is_new_chat: this.messages.length === 1
    };
    // Push user message
    this.messages.push({ from: 'user', text: input , session_id: questionObj.session_id, showPopup: false});

    this.documentsService.askMortgage(questionObj).subscribe((response) => {
      const responseObj: QuestionModel = response;

      let answer: string = '';
      if (responseObj.answer == 'None' && responseObj.message) {
        answer = responseObj.message;
      } else {
        answer = responseObj.answer ?? 'No answer';
      }
      this.isTyping = false;
      this.messages.push({ from: 'bot', text: answer, prompt_id: responseObj.prompt_id, session_id: responseObj.session_id , showPopup:false});
    });
  }

  sendMessage() {
    const input = this.userInput.trim();
    if (!input) return;
    this.isTyping = true;

    this.fetchAnswer();
    // Push user message
    // this.messages.push({ from: 'user', text: input });

    // Simulate bot reply (replace with API call for real bot)
    // setTimeout(() => {
    //   this.messages.push({ from: 'bot', text: `You asked: "${input}" — here's a smart reply.` });
    // }, 800);
    this.userInput = '';
  }



  onLikedFeedback(message: Message) {
    this.messages = this.messages.map((msg) => {
      if (message?.prompt_id && message.prompt_id === msg?.prompt_id) {
        return {
          ...msg,
          showPopup: true,
          feedback: {
            ...this.feedbackService.getDefaultFeedbackValue(AI_MODEL.ASK_GRAPH),
            isLiked: true,
            isDisliked: null
          },
        }
      }
      return msg
    })
    this.question = this.feedbackLikedQuestion
    this.options = this.feedbackLikedOptions
    // this.showFeedback = true
  }

  onDisLikedFeedback(message: Message) {
    this.messages = this.messages.map((msg) => {
      if (message?.prompt_id && message.prompt_id === msg?.prompt_id) {
        return {
          ...msg,
          showPopup: true,
          feedback: {
            ...this.feedbackService.getDefaultFeedbackValue(AI_MODEL.ASK_GRAPH),
            isDisliked: true,
            isLiked: null
          },
        }
      }
      return msg
    })
    this.question = this.feedbackDisLikedQuestion
    this.options = this.feedbackDislikedOptions
    // this.showFeedback = true
  }

  handleClose(message: Message) {
    message.showPopup = false;
  }

  // handleClose(event: boolean) {
  //   this.showFeedback = false
  // }


  handleFeedbackSubmit(event: FeedbackEvent, message: Message) {
    const payload = this.feedbackService.buildFeedbackPayload(event, message);
    message.showPopup = false;
    if (payload) {
      this.feedbackService.sendFeedback(payload).pipe(take(1)).subscribe();
    }
  }
  

  // handleFeedbackSubmit(event: FeedbackEvent, message: Message) {
  //   const payload = this.feedbackService.buildFeedbackPayload(event, message)
  //   if(payload) this.feedbackService.sendFeedback(payload).pipe(take(1)).subscribe()
  // }
}
