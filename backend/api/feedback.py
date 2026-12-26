from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from pydantic import BaseModel, ConfigDict
from typing import Optional
from utils.database import get_database
from config import config
from logger import enhanced_logger

router = APIRouter(prefix="/feedback", tags=["Feedback"])



class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selectedOption: Optional[str] = None  
    isLiked: Optional[bool] = None        
    isDisliked: Optional[bool] = None     
    promptId: str                         
    comment: Optional[str] = None        
    model_enum: str  
    session_id: str                     


@router.post("/")
async def submit_feedback(
    feedback_data: FeedbackRequest,
):
    """
    Updates feedback for a specific conversation turn identified by:
    session_id + model_enum + prompt_id
    """
    try:
        db = get_database()
        collection = db[config.CHAT_HISTORY_COLLECTION]

        feedback_value = (
            "Liked" if feedback_data.isLiked else
            "Disliked" if feedback_data.isDisliked else None
        )
        session_id = feedback_data.session_id

        conversation_field = f"conversation.{feedback_data.model_enum}"

        # Step 1️⃣ — Fetch the document for this session
        document = await collection.find_one({"session_id": session_id})
        if not document:
            raise HTTPException(status_code=404, detail=f"No record found for session_id={session_id}")

        # Step 2️⃣ — Safely find the exact indices (outer + inner)
        outer_idx, inner_idx = None, None
        for i, outer_list in enumerate(document.get("conversation", {}).get(feedback_data.model_enum, [])):
            for j, inner_obj in enumerate(outer_list):
                if inner_obj.get("prompt_id") == feedback_data.promptId:
                    outer_idx, inner_idx = i, j
                    break
            if outer_idx is not None:
                break

        if outer_idx is None or inner_idx is None:
            raise HTTPException(
                status_code=404,
                detail=f"No matching record found for session_id={session_id}, model_enum={feedback_data.model_enum}, prompt_id={feedback_data.promptId}",
            )

        # Step 3️⃣ — Build the dynamic update path
        update_path_feedback = f"{conversation_field}.{outer_idx}.{inner_idx}.response.response_feedback"
        update_path_category = f"{conversation_field}.{outer_idx}.{inner_idx}.response.response_category"
        update_path_comments = f"{conversation_field}.{outer_idx}.{inner_idx}.response.response_comments"

        # Step 4️⃣ — Perform the update
        result = await collection.update_one(
            {"session_id": session_id},
            {
                "$set": {
                    update_path_feedback: feedback_value,
                    update_path_category: feedback_data.selectedOption,
                    update_path_comments: feedback_data.comment,
                }
            },
        )

        if result.modified_count == 0:
            raise HTTPException(status_code=500, detail="Failed to update feedback")

        enhanced_logger.info(
            f"✅ Feedback updated for session_id={session_id}, model_enum={feedback_data.model_enum}, prompt_id={feedback_data.promptId}"
        )

        return {"status": "success", "message": "Feedback updated successfully"}

    except HTTPException:
        raise
    except Exception as e:
        enhanced_logger.exception("Error updating feedback", exc_info=e)
        raise HTTPException(status_code=500, detail="Internal Server Error")
