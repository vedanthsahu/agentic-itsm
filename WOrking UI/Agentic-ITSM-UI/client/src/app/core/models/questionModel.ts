export interface QuestionModel {
    question: string;
    answer?: string;
    message?: string;
    session_id?: string;
    user_email?: string;
    prompt_id?: string;
    is_new_chat?: boolean;
 ticket_create?: boolean;
    // Add these for ticket fields if backend expects them separately (optional, only if needed)
    caller_id?: string;
    description?: string;
    category?: string;
    subcategory?: string;
    work_notes?: string;
    system?: string;
    product?: string;
}
