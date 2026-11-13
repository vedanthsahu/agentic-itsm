from pydantic import BaseModel,Field
from typing import Optional

class QuestionRequest(BaseModel):
    question: str
    user_email: str = Field(..., description="The email of the user asking the question.")
    session_id: Optional[str] = None
    is_new_chat: Optional[bool] = False
    ticket_create : Optional[bool] = False
