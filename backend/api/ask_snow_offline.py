from fastapi import APIRouter, Depends, HTTPException
from typing import Optional
from bson import ObjectId
import numpy as np
import time
import json 

from models.question_request import QuestionRequest
from utils.chat_history import get_chat_history
from utils.custom_chat_history import ChatModelEnum
from services.rag_snow_service_offline import generate_answer_from_question 
from services.milvus_service import ensure_milvus_loaded
from logger import enhanced_logger, log_execution_time
from utils.login import LoggedInUser, current_user
from utils.database import get_database

router = APIRouter()

async def get_user_permissions_filter(user_id: str) -> str:
    """
    Constructs a Milvus filter expression based on the user's role and tenant.
    """
    db = get_database()
    
    # 1. Fetch user to get their role and tenant
    user_doc = await db["users"].find_one({"user_email": user_id})
    if not user_doc:
        enhanced_logger.warning(f"User not found for user_id: {user_id}")
        raise HTTPException(status_code=404, detail="User not found")

    user_role = user_doc.get("roles", [None])[0] 
    tenant_id = user_doc.get("tenant_id")

    if not user_role or not tenant_id:
        enhanced_logger.error(f"User {user_id} is missing role or tenant_id.")
        raise HTTPException(status_code=403, detail="User permissions not configured")

    # 2. Build filter based on role
    tenant_filter = f'tenant_id == "{tenant_id}"'
    
    if user_role == "superadmin":
        enhanced_logger.info(f"User {user_id} is a superadmin. Accessing all documents for tenant {tenant_id}.")
        return tenant_filter

    # 3. For other roles, fetch allowed categories from access_policies
    policy_doc = await db["access_policies"].find_one({"role_name": user_role, "tenant_id": tenant_id})
    if not policy_doc or "allowed_categories" not in policy_doc:
        enhanced_logger.warning(f"No access policy found for role '{user_role}' in tenant '{tenant_id}'. Access denied.")
        # Return a filter that will match nothing
        return f'tenant_id == "_{tenant_id}_" and category == "__no_access__"'

    allowed_categories = policy_doc["allowed_categories"]
    if not allowed_categories:
        enhanced_logger.warning(f"Policy for role '{user_role}' has no allowed categories. Access denied.")
        return f'tenant_id == "_{tenant_id}_" and category == "__no_access__"'
    
    # Format categories for the "IN" operator: ["cat1", "cat2"] -> '"cat1", "cat2"'
    categories_json_str = json.dumps(allowed_categories)
    category_filter = f"category IN {categories_json_str}"
    
    # Combine filters
    final_filter = f"{tenant_filter} and {category_filter}"
    enhanced_logger.info(f"Constructed filter for user {user_id}: {final_filter}")
    
    return final_filter


@router.post("/asksnowoffline")
@log_execution_time(logger_method='info')
async def ask_question(request: QuestionRequest, user: LoggedInUser = Depends(current_user)):
    """Ask a question and get an answer based on uploaded documents and user permissions."""
    session_id = request.session_id or str(ObjectId())
    enhanced_logger.info(f"Received question from user '{user.email}' for session_id: {session_id}")
    
    try:
        # Ensure Milvus is ready
        await ensure_milvus_loaded()
        
        # 1. Get the base security filter expression for the user
        security_filter = await get_user_permissions_filter(user.email)

        # 2. Add the file type filter to ONLY INCLUDE structured data files
        file_type_filter = '(filename LIKE "%.csv" or filename LIKE "%.xls" or filename LIKE "%.xlsx")'

        # 3. Combine the filters
        final_filter = f"{file_type_filter}"
        enhanced_logger.info(f"Final filter for user '{user.email}' on /asksnow endpoint: {final_filter}")

        # Get chat history for this session
        chat_history = get_chat_history(session_id, ChatModelEnum.ASK_SNOW_OFFLINE, is_new_chat=request.is_new_chat, user_email=user.email)
        await chat_history.load()
        
        # Generate answer, passing the final combined filter to the RAG service
        result = await generate_answer_from_question(request.question, chat_history, final_filter)
        
        answer = result["answer"]
        
        # Add to chat history
        prompt_id = chat_history.add_user_message(
            message=request.question, 
            vector_search_query=result.get("vector_search_query")
        )
        await chat_history.add_ai_message(
            message=answer, 
            processing_time=result.get("processing_time")
        )
        
        enhanced_logger.info(f"Successfully generated answer for session_id: {session_id}")
        
        return {
            "question": request.question,
            "answer": answer,
            "message": "Success",
            "session_id": session_id,
            "prompt_id": prompt_id 
        }
    except HTTPException as he:
        # Re-raise HTTP exceptions to preserve status codes
        raise he
    except Exception as e:
        enhanced_logger.exception(f"An error occurred while processing the question for session_id: {session_id}", exc_info=e)
        raise HTTPException(status_code=500, detail="An internal error occurred while processing the question.")