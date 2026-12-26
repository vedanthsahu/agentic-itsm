from pydantic import BaseModel, ConfigDict, Field
from typing import Optional

class QuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    user_email: str = Field(..., description="The email of the user asking the question.")
    session_id: Optional[str] = None
    is_new_chat: Optional[bool] = False
    ticket_create : Optional[bool] = False
