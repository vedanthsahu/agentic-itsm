from fastapi import APIRouter, HTTPException, Query
from bson import ObjectId
from langchain_core.messages import HumanMessage, AIMessage
from typing import Optional

from utils.chat_history import get_chat_history
from utils.custom_chat_history import ChatModelEnum
from logger import enhanced_logger, log_execution_time

router = APIRouter()

@router.get("/chat-history/{session_id}")
@log_execution_time(logger_method='info')
async def get_chat_history_endpoint(
    session_id: str,
    model_enum: Optional[str] = Query(None, description="Model enum (e.g., 'ask', 'ask_snow', 'ask_graph')"),
    user_email: Optional[str] = Query(None, description="User email for fetching tenant_id and user_id")
):
    """Get the chat history for a specific session."""
    enhanced_logger.info(f"Fetching chat history for session_id: {session_id}, model_enum: {model_enum}, user_email: {user_email}")
    try:
        # Default to ASK if model_enum not provided
        if not model_enum:
            model_enum = ChatModelEnum.ASK.value
        else:
            # Convert string to enum value
            try:
                if hasattr(ChatModelEnum, model_enum.upper().replace("-", "_")):
                    model_enum = ChatModelEnum[model_enum.upper().replace("-", "_")].value
                else:
                    model_enum = model_enum  # Use as-is if enum lookup fails
            except (AttributeError, KeyError):
                model_enum = model_enum  # Use as-is if enum lookup fails
        
        chat_history = get_chat_history(session_id, model_enum, is_new_chat=False, user_email=user_email)
        await chat_history.load()
        messages = []
        
        for msg in chat_history.messages:
            if isinstance(msg, HumanMessage):
                messages.append({"role": "user", "content": msg.content})
            elif isinstance(msg, AIMessage):
                messages.append({"role": "assistant", "content": msg.content})
        
        enhanced_logger.info(f"Successfully fetched chat history for session_id: {session_id}")
        return {
            "session_id": session_id,
            "messages": messages
        }
    except Exception as e:
        enhanced_logger.exception(
            "Failed to get chat history",
            exc_info=e,
            extra_data={"session_id": session_id}
        )
        raise HTTPException(status_code=500, detail=f"Failed to get chat history: {str(e)}")

@router.delete("/chat-history/{session_id}")
@log_execution_time(logger_method='info')
async def clear_chat_history_endpoint(
    session_id: str,
    model_enum: Optional[str] = Query(None, description="Model enum (e.g., 'ask', 'ask_snow', 'ask_graph')"),
    user_email: Optional[str] = Query(None, description="User email for fetching tenant_id and user_id")
):
    """Clear the chat history for a specific session."""
    enhanced_logger.info(f"Clearing chat history for session_id: {session_id}, model_enum: {model_enum}, user_email: {user_email}")
    try:
        # Default to ASK if model_enum not provided
        if not model_enum:
            model_enum = ChatModelEnum.ASK.value
        else:
            # Convert string to enum value
            try:
                if hasattr(ChatModelEnum, model_enum.upper().replace("-", "_")):
                    model_enum = ChatModelEnum[model_enum.upper().replace("-", "_")].value
                else:
                    model_enum = model_enum  # Use as-is if enum lookup fails
            except (AttributeError, KeyError):
                model_enum = model_enum  # Use as-is if enum lookup fails
        
        chat_history = get_chat_history(session_id, model_enum, is_new_chat=False, user_email=user_email)
        await chat_history.clear()
        
        enhanced_logger.info(
            "Chat history cleared",
            extra_data={"session_id": session_id}
        )
        
        return {
            "message": f"Chat history cleared for session {session_id}"
        }
    except Exception as e:
        enhanced_logger.exception(
            "Failed to clear chat history",
            exc_info=e,
            extra_data={"session_id": session_id}
        )
        raise HTTPException(status_code=500, detail=f"Failed to clear chat history: {str(e)}")
