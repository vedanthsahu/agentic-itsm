#asksnow
from fastapi import APIRouter, Depends, HTTPException
from typing import Optional
from bson import ObjectId
import time
import json
import asyncio
from services.snow_create_ticket_service import create_snow_ticket
from models.question_request import QuestionRequest
from utils.chat_history import get_chat_history
from utils.custom_chat_history import ChatModelEnum
from services.rag_snow_service_live import generate_answer_from_question
from logger import enhanced_logger, log_execution_time
from utils.login import LoggedInUser, current_user

router = APIRouter()


@router.post("/asksnowlive")
@log_execution_time(logger_method='info')
async def ask_question(request: QuestionRequest, user: LoggedInUser = Depends(current_user)):
    """Handle all ServiceNow chat interactions."""
    session_id = request.session_id or str(ObjectId())
    enhanced_logger.info(
        f"Received question from '{user.email}' for session_id: {session_id}"
    )

    try:
        # -------------------------
        # Load chat history FIRST
        # -------------------------
        chat_history = get_chat_history(
            session_id,
            ChatModelEnum.ASK_SNOW_LIVE,
            is_new_chat=request.is_new_chat,
            user_email=user.email
        )
        await chat_history.load()
        try:
            parsed = json.loads(request.question)
            if isinstance(parsed, dict) and request.ticket_create is True:
                payload = dict(parsed)
                payload.pop("ticket_create", None)
                enhanced_logger.info(
        f"Received payload {payload}"
    )

                # Create SNOW ticket
                result = await asyncio.to_thread(create_snow_ticket, payload)

                # Normalize response
                if isinstance(result, dict) and "result" in result:
                    info = result["result"]
                elif isinstance(result, dict) and "data" in result:
                    info = result["data"].get("result", result["data"])
                else:
                    info = result

                ticket_number = info.get("number", info.get("sys_id", "UNKNOWN"))
                ticket_status = info.get("status", "Success")

                answer_html = f"""
<b>ServiceNow Ticket Created Successfully</b><br>
<b>Ticket Number:</b> {ticket_number}<br><br/>
<b>Ticket Details:</b><br>

<b>User:</b> {payload.get("caller_id", "")}<br>
<b>Short Description:</b> {payload.get("short_description", "")}<br>
<b>Description:</b> {payload.get("description", "")}<br>
<b>Category:</b> {payload.get("category", "")}<br>
<b>Subcategory:</b> {payload.get("subcategory", "")}<br>
<b>Assignment Group:</b>Agentic ITSM<br> 
"""

                # Save history
                prompt_id = chat_history.add_user_message(message=request.question)
                await chat_history.add_ai_message(
                    message=answer_html, processing_time=0.0
                )

                return {
                    "question": request.question,
                    "answer": answer_html,
                    "message": "Success",
                    "session_id": session_id,
                    "prompt_id": prompt_id,
                    "ticket_create": False 
                }

        except Exception:
            enhanced_logger.info(
        f"Exception of Create_Ticket flow, question is not Json Payload."
    )
            pass  
        # -------------------------
        # NORMAL FLOW (LLM + Graph)
        # -------------------------

        file_type_filter = '(filename LIKE "%.csv" or filename LIKE "%.xls" or filename LIKE "%.xlsx")'
        final_filter = file_type_filter
        enhanced_logger.info(
            f"Final filter for user '{user.email}': {final_filter}"
        )

        result = await generate_answer_from_question(
            request.question,
            chat_history,
            final_filter
        )

        answer = result["answer"]
        ticket_create = result["ticket_create"]

        # Save history
        prompt_id = chat_history.add_user_message(
            message=request.question,
            vector_search_query=result.get("vector_search_query")
        )
        await chat_history.add_ai_message(
            message=answer,
            processing_time=result.get("processing_time")
        )

        return {
            "question": request.question,
            "answer": answer,
            "message": "Success",
            "session_id": session_id,
            "prompt_id": prompt_id,
            "ticket_create": ticket_create
        }

    except HTTPException as he:
        raise he
    except Exception as e:
        enhanced_logger.exception(
            f"Error processing question for {session_id}", exc_info=e
        )
        raise HTTPException(
            status_code=500,
            detail="Internal Server Error while processing the question."
        )
