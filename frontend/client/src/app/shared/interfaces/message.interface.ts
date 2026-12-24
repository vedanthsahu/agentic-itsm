import { FeedbackPayload } from "../../core/services/feedback.service";
import { AI_MODEL } from "../enums/model.enum";

export interface Feedback {
  isLiked: boolean | null;
  isDisliked: boolean | null;
  selectedOption: string | null;
  comment: string;
  model_enum: AI_MODEL;
}

// export interface Message {
//   from: 'user' | 'bot';
//   text: string,
//   prompt_id?: string,
//   session_id?: string
//   feedback?: Feedback
// }

export interface Message {
  from: 'user' | 'bot';
  text: string;
  prompt_id?: string;
  session_id?: string;
  feedback?: Feedback;
  showPopup: boolean;
}

