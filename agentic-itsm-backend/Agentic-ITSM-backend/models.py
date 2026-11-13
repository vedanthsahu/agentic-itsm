from pydantic import BaseModel
from typing import Optional, List

class Data(BaseModel):
    name: str
    age: int
    place: str

class QuestionRequest(BaseModel):
    question: str
    session_id: Optional[str] = None
