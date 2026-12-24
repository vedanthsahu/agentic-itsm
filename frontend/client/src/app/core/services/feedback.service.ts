import { HttpClient } from "@angular/common/http";
import { Injectable } from "@angular/core";
import { environment } from "../../../environments/environment";
import { AI_MODEL } from "../../shared/enums/model.enum";
import { FeedbackEvent } from "../../shared/components/feedback/feedback.component";
import { Message } from "../../shared/interfaces/message.interface";

export interface FeedbackPayload {
    isLiked: boolean | null;
    isDisliked: boolean | null;
    promptId: string;
    session_id: string
    selectedOption: string | null;
    comment: string;
    model_enum: AI_MODEL;
}

export interface FeedbackResponse {
    message: string;
    status: string;
}

@Injectable({ providedIn: 'root' })

export class FeedbackService {
    private baseUrl = `${environment.apiUrl}`;
    constructor(
        private readonly http: HttpClient
    ) { }

    getDefaultFeedbackValue(model: AI_MODEL) {
        return {
            isLiked: null,
            isDisliked: null,
            selectedOption: null,
            comment: '',
            model_enum: model
        }
    }

    buildFeedbackPayload(event: FeedbackEvent, message: Message) {
        if (!message?.prompt_id && !message?.feedback) return;
        const payload: FeedbackPayload = {
            isLiked: message.feedback?.isLiked as boolean,
            isDisliked: message.feedback?.isDisliked as boolean,
            promptId: message.prompt_id as string,
            session_id: message.session_id as string,
            selectedOption: event.selectedOption,
            comment: event.comment.trim(),
            model_enum: message.feedback?.model_enum as AI_MODEL,
        }

        return payload
    }

    sendFeedback(data: FeedbackPayload) {
        return this.http.post<FeedbackResponse>(`${this.baseUrl}/feedback/`, data);
    }
}