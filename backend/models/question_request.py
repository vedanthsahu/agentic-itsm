from pydantic import BaseModel, ConfigDict
from typing import Optional

class QuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    session_id: Optional[str] = None
    is_new_chat: Optional[bool] = False
    ticket_create : Optional[bool] = False
