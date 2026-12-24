import { ChangeDetectorRef, Component, ElementRef, OnInit, ViewChild } from '@angular/core';
import { CommonModule } from '@angular/common';
import { DividerModule } from 'primeng/divider';
import { SkeletonModule } from 'primeng/skeleton';
import { FormsModule } from '@angular/forms';
import { InputTextModule } from 'primeng/inputtext';
import { ButtonModule } from 'primeng/button';
import { DocumentsService } from '../../core/services/documents.service';
import { QuestionModel } from '../../core/models/questionModel';
import { v4 as uuidv4 } from 'uuid';
import { HeaderComponent } from '../../core/components/header/header.component';
import { AuthService } from '../../core/services/auth.service';
import { AccordionModule } from 'primeng/accordion';
import { FeedbackComponent, FeedbackEvent } from '../../shared/components/feedback/feedback.component';
import { FeedbackService } from '../../core/services/feedback.service';
import { AI_MODEL } from '../../shared/enums/model.enum';
import { take } from 'rxjs/operators';
import { Message } from '../../shared/interfaces/message.interface';
import { FeedbackDislikedOptions, FeedbackDisLikedQuestion, FeedbackLikedOptions, FeedbackLikedQuestion } from '../../shared/constants/feedback.constant';


@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [
    DividerModule,
    CommonModule,
    SkeletonModule,
    FormsModule,
    InputTextModule,
    ButtonModule,
    HeaderComponent,
    AccordionModule,
    FeedbackComponent
  ],
  providers: [AuthService],
  templateUrl: './dashboard.component.html',
  styleUrl: './dashboard.component.scss',
})
export class DashboardComponent implements OnInit {
  isLoading: boolean = false;
  isDynamicLoading: boolean = false;
  sessionId: string = '';
  userData!:any;
  feedbackLikedQuestion = FeedbackLikedQuestion
  feedbackLikedOptions = FeedbackLikedOptions
  feedbackDisLikedQuestion = FeedbackDisLikedQuestion
  feedbackDislikedOptions = FeedbackDislikedOptions
  // showFeedback = false;
  question = '';
  options: string[] = []
  
  @ViewChild('chatContainer') chatContainer?: ElementRef;

  ngAfterViewChecked() {
    this.scrollToBottom();
  }

  isTyping: boolean = false;
  userInput = '';
  // messages: Message [] = [
  //   { from: 'bot', text: 'Hello! How can I assist you today?' },
  // ];
  messages: Message[] = [
    { from: 'bot', text: 'Hello! How can I assist you today?', showPopup: false },
  ];

  constructor(
    private documentsService: DocumentsService, 
    private readonly authService: AuthService,
    private readonly feedbackService: FeedbackService
  ) {}

  ngOnInit(): void {
    this.userData= this.authService.getUser();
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
      session_id: this.userData.session_id,
      user_email:this.userData.user_email,
      is_new_chat: this.messages.length === 1
    };
    // Push user message
    this.messages.push({ from: 'user', text: input , session_id: questionObj.session_id, showPopup:false});

    this.documentsService.fetchAnswer(questionObj).subscribe((response) => {
      const responseObj: QuestionModel = response;

      let answer: string = '';
      if (responseObj.answer == 'None' && responseObj.message) {
        answer = responseObj.message;
      } else {
        answer = responseObj.answer ?? 'No answer';
      }
      this.isTyping = false;
      // this.messages.push({ from: 'bot', text: answer, prompt_id: responseObj.prompt_id, session_id: responseObj.session_id  });
      this.messages.push({
        from: 'bot',
        text: answer,
        prompt_id: responseObj.prompt_id,
        session_id: responseObj.session_id,
        showPopup: false
      });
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

  // onLikedFeedback(message: Message) {
  //   this.messages = this.messages.map((msg) => {
  //       if (message?.prompt_id && message.prompt_id === msg?.prompt_id) {
  //         return {
  //           ...msg,
  //           feedback: {
  //             ...this.feedbackService.getDefaultFeedbackValue(AI_MODEL.ASK),
  //             isLiked: true,
  //             isDisLiked: null
  //           },
  //         }
  //       }
  //       return msg
  //   })
  //   this.question = this.feedbackLikedQuestion
  //   this.options = this.feedbackLikedOptions
  //   this.showFeedback = true
  // }

  onLikedFeedback(message: Message) {
    this.messages = this.messages.map((msg) => {
      if (msg.prompt_id === message.prompt_id) {
        return {
          ...msg,
          feedback: {
            ...this.feedbackService.getDefaultFeedbackValue(AI_MODEL.ASK),
            isLiked: true,
            isDisliked: null
          },
          showPopup: true
        };
      }
      return { ...msg, showPopup: false }; // close others
    });
  
    this.question = this.feedbackLikedQuestion;
    this.options = this.feedbackLikedOptions;
  }
  
  

  // onDisLikedFeedback(message: Message) {
  //   this.messages = this.messages.map((msg) => {
  //     if (message?.prompt_id && message.prompt_id === msg?.prompt_id) {
  //       return {
  //         ...msg,
  //         feedback: {
  //           ...this.feedbackService.getDefaultFeedbackValue(AI_MODEL.ASK),
  //           isDisLiked: true,
  //           isLiked: null
  //         },
  //       }
  //     }
  //     return msg
  //   })
  //   this.question = this.feedbackDisLikedQuestion
  //   this.options = this.feedbackDislikedOptions
  //   this.showFeedback = true
  // }

  onDisLikedFeedback(message: Message) {
    this.messages = this.messages.map((msg) => {
      if (msg.prompt_id === message.prompt_id) {
        return {
          ...msg,
          feedback: {
            ...this.feedbackService.getDefaultFeedbackValue(AI_MODEL.ASK),
            isDisliked: true,
            isLiked: null
          },
          showPopup: true
        };
      }
      return { ...msg, showPopup: false }; 
    });
  
    this.question = this.feedbackDisLikedQuestion;
    this.options = this.feedbackDislikedOptions;
  }
  
  

  // handleClose(event: boolean) {
  //   this.showFeedback = false
  // }

  handleClose(event: boolean, message: Message) {
    message.showPopup = false;
  }

  // handleFeedbackSubmit(event: FeedbackEvent, message: Message) {
  //  const payload = this.feedbackService.buildFeedbackPayload(event, message)
  //  if(payload) this.feedbackService.sendFeedback(payload).pipe(take(1)).subscribe()
  // }

  handleFeedbackSubmit(event: FeedbackEvent, message: Message) {
    message.showPopup = false;
  
    const payload = this.feedbackService.buildFeedbackPayload(event, message);
    if (payload) {
      this.feedbackService.sendFeedback(payload)
        .pipe(take(1))
        .subscribe();
    }
  }
  

}
