from fastapi import APIRouter, Depends, HTTPException
from typing import Optional
from bson import ObjectId
import time

from models.question_request import QuestionRequest
from utils.chat_history import get_chat_history
from utils.custom_chat_history import ChatModelEnum
from services.rag_confluence_service import generate_answer_from_question
from logger import enhanced_logger, log_execution_time
from utils.login import LoggedInUser, current_user

router = APIRouter()


@router.post("/confluence-api")
@log_execution_time(logger_method='info')
async def ask_confluence_question(request: QuestionRequest, user: LoggedInUser = Depends(current_user)):
    """Ask a question and get an answer based on Confluence knowledge base."""
    session_id = request.session_id or str(ObjectId())
    
    enhanced_logger.info(
        f"Confluence query received | User: {user.email} | Session: {session_id}"
    )
    
    try:
        enhanced_logger.info(
            "Loading chat history for session context"
        )
        chat_history = get_chat_history(session_id, ChatModelEnum.ASK_CONFLUENCE, is_new_chat=request.is_new_chat, user_email=user.email)
        await chat_history.load()
        
        enhanced_logger.info(
            "Initiating Confluence RAG workflow | Classifying query and searching knowledge base"
        )
        result = await generate_answer_from_question(
            question=request.question, 
            chat_history=chat_history, 
            session_id=session_id
        )
        
        answer = result["answer"]
        sources = result.get("sources", [])
        
        enhanced_logger.info(
            "Confluence search completed | Persisting conversation turn"
        )
        prompt_id = chat_history.add_user_message(
            message=request.question, 
            vector_search_query=result.get("vector_search_query")
        )
        await chat_history.add_ai_message(
            message=answer, 
            processing_time=result.get("processing_time")
        )
        
        enhanced_logger.info(
            f"Confluence query processed successfully | Session: {session_id} | Sources: {len(sources)}"
        )
        
        return {
            "question": request.question,
            "answer": answer,
            "sources": sources,
            "message": "Success",
            "session_id": session_id,
            "prompt_id": prompt_id 
        }
    except HTTPException as he:
        enhanced_logger.error(
            f"Confluence query failed | HTTP error | Session: {session_id}",
            exc_info=True
        )
        raise he
    except Exception as e:
        enhanced_logger.error(
            f"Confluence query failed | Unexpected error | Session: {session_id}",
            exc_info=True
        )
        raise HTTPException(status_code=500, detail="An internal error occurred while processing the question.")
