from fastapi import APIRouter, Depends, HTTPException
from typing import Optional
from bson import ObjectId
import time

from models.question_request import QuestionRequest
from utils.chat_history import get_chat_history
from utils.custom_chat_history import ChatModelEnum
from services.graph_rag_service import generate_answer_from_graph_question
from logger import enhanced_logger, log_execution_time
from utils.login import LoggedInUser, current_user

router = APIRouter()

# async def get_user_permissions_filter(user_id: str) -> str:
#     """
#     Constructs a filter expression based on the user's role and tenant for graph database.
#     (Not implemented for graph database yet, placeholder for future use)
#     """
#     enhanced_logger.warning(f"Permissions not implemented for graph database for user_id: {user_id}")
#     return ""


@router.post("/ask_graph")
@log_execution_time(logger_method='info')
async def ask_graph_question(request: QuestionRequest, user: LoggedInUser = Depends(current_user)):
    """Ask a question and get an answer based on the graph database."""
    session_id = request.session_id or str(ObjectId())
    enhanced_logger.info(f"Received graph question from user '{user.email}' for session_id: {session_id}")
    
    try:
        # 1. Get the base security filter expression for the user (placeholder)
        # security_filter = await get_user_permissions_filter(user.email)
        
        # Get chat history for this session
        chat_history = get_chat_history(session_id, ChatModelEnum.ASK_GRAPH, is_new_chat=request.is_new_chat, user_email=user.email)
        await chat_history.load()
        
        # Generate answer from the graph database
        result = await generate_answer_from_graph_question(request.question, chat_history)
        
        answer = result["answer"]
        
        # Add to chat history (token counting happens automatically)
        prompt_id = chat_history.add_user_message(
            message=request.question, 
            vector_search_query=result.get("vector_search_query")
        )
        await chat_history.add_ai_message(
            message=answer, 
            processing_time=result.get("processing_time")
        )
        
        enhanced_logger.info(f"Successfully generated graph answer for session_id: {session_id}")
        
        return {
            "question": request.question,
            "answer": answer,
            "message": "Success",
            "session_id": session_id,
            "prompt_id": prompt_id,
            "graph_entities": result.get("entities", []),
            "graph_relationships": result.get("relationships", []),
            "graph_chunks": result.get("chunks", []),
            "graph_communities": result.get("communities", [])
        }
    except HTTPException as he:
        # Re-raise HTTP exceptions to preserve status codes
        raise he
    except Exception as e:
        enhanced_logger.exception(f"An error occurred while processing the graph question for session_id: {session_id}", exc_info=e)
        raise HTTPException(status_code=500, detail="An internal error occurred while processing the graph question.")
