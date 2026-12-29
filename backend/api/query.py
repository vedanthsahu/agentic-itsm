from fastapi import APIRouter, Depends, HTTPException, Header
from typing import Optional
from bson import ObjectId
import numpy as np
import time
import json
import os

from models.question_request import QuestionRequest
from utils.chat_history import get_chat_history
from utils.custom_chat_history import ChatModelEnum
from services.query_service import generate_answer_from_question
from services.milvus_service import ensure_milvus_loaded
from logger import enhanced_logger, log_execution_time
from utils.login import LoggedInUser, current_user
from utils.database import get_database
from services.orchestration_service import generate_response, fetch_raw_data
from utils.guardrail import apply_aws_guardrail

router = APIRouter()


async def get_user_permissions_filter(user_email: str) -> str:
    """Build Milvus filter expression from user's role-based document permissions."""
 
    db = get_database()
 
    # Log connection info
 
    # Fetch user document
    user_doc = await db["users"].find_one({"user_email": user_email})
    if not user_doc:
        enhanced_logger.error(f"[USERS] No user found for {user_email}")
        raise HTTPException(status_code=404, detail="User not found")
 
    if not user_doc.get("is_active", True) or user_doc.get("is_deleted", False):
        enhanced_logger.warning(f"[USERS] User {user_email} inactive or deleted")
        raise HTTPException(status_code=403, detail="User not active")
 
    tenant_id = user_doc.get("tenant_id")
    user_roles = user_doc.get("roles", [])
    if not tenant_id or not user_roles:
        enhanced_logger.error(f"[USERS] Tenant or roles missing for {user_email}")
        raise HTTPException(status_code=403, detail="User permissions not configured")
 
    enhanced_logger.info(f"[USERS] Found {user_email} | tenant={tenant_id} | roles={user_roles}")
 
    # Fetch roles that match user roles and tenant
    role_filter = {"tenant_id": tenant_id, "role_id": {"$in": user_roles}}
    role_cursor = db["roles"].find(role_filter, {"permissions": 1, "role_id": 1, "_id": 0})
 
    all_permissions = set()
    matched_roles = []
    async for role_doc in role_cursor:
        matched_roles.append(role_doc["role_id"])
        for perm in role_doc.get("permissions", []):
            all_permissions.add(perm.lower())
 
    enhanced_logger.info(f"[ROLES] Matched roles={matched_roles} | permissions={list(all_permissions)}")
 
    if not all_permissions:
        raise HTTPException(status_code=403, detail="No valid permissions found")
 
    # Query docs.files by permissions (category)
    # file_filter = {
    #     "tenant_id": tenant_id,
    #     "category": {"$in": list(all_permissions)},
    # }

    file_filter = {
        "$and": [
            {"tenant_id": tenant_id},
            {
                "$or": [
                    {"category": "public"},
                    {"category": {"$in": list(all_permissions)}},
                ]
            },
        ]
    }
    file_cursor = db["docs.files"].find(file_filter, {"_id": 1, "category": 1})
 
    accessible_file_ids = []
    async for file_doc in file_cursor:
        accessible_file_ids.append(str(file_doc["_id"]))
 
    enhanced_logger.info(f"[DOCS.FILES] {len(accessible_file_ids)} accessible files for {user_email}")
 
    if not accessible_file_ids:
        raise HTTPException(status_code=403, detail="No accessible documents")
 
    # Build final Milvus filter
    file_ids_json = json.dumps(accessible_file_ids)
    final_filter = f'tenant_id == "{tenant_id}" and file_id in {file_ids_json}'
    enhanced_logger.info(f"[FINAL FILTER] {final_filter}")
 
    return final_filter


@router.post("/query")
@log_execution_time(logger_method='info')
async def ask_question(request: QuestionRequest,
                       user: LoggedInUser = Depends(current_user),
                       guardrail_enabled_input: bool = Header(True, alias="X-Guardrail-PIIMASKING-Input"),
                       guardrail_enabled_output: bool = Header(True, alias="X-Guardrail-PIIMASKING-Output"),):
    """Ask a question and get an answer based on uploaded documents and user permissions."""
    session_id = request.session_id or str(ObjectId())
    enhanced_logger.info(f"Received question from user '{user.email}' for session_id: {session_id}")
    
    try:
        if guardrail_enabled_input:
            enhanced_logger.info(f"[START] [Guardrail] Guardrail processing for User Question...")
            guarded_input = apply_aws_guardrail(request.question)
            if guarded_input["action"] == "BLOCKED" or guarded_input["action"] == "MASKED":
                enhanced_logger.info(f"[DONE] [Guardrail] Guardrail Blocked/Masked User Question...")
                return {
                    "question": request.question,
                    "answer": "Your input contains sensitive/unethical/offensive information. Please try to rephrase your question.",
                    "sources": [],
                    "message": "Success",
                    "session_id": session_id,
                    "prompt_id": [] 
                }   

            enhanced_logger.info(f"[DONE] [Guardrail] Guardrail Approved User Question...")
        # Prepare Milvus. If it is down, the other sources can still answer.
        try:
            await ensure_milvus_loaded()
        except Exception as e:
            enhanced_logger.warning(f"Milvus is not available, continuing without it: {e}")
        
        # 1. Get the base security filter expression for the user
        security_filter = await get_user_permissions_filter(user.email)
        
        # 2. Add the file type filter to EXCLUDE structured data files
        file_type_filter = '(NOT filename LIKE "%.csv" and NOT filename LIKE "%.xls" and NOT filename LIKE "%.xlsx")'
        
        # 3. Combine the filters
        final_filter = f"({security_filter}) and {file_type_filter}"
        enhanced_logger.info(f"Final filter for user '{user.email}' on /ask endpoint: {final_filter}")

        # Get chat history for this session
        chat_history = get_chat_history(session_id, ChatModelEnum.QUERY, is_new_chat=request.is_new_chat, user_email=user.email)
        await chat_history.load()
        
        # Generate answer, passing the final combined filter to the RAG service
        
        #Call the orchestration service that trigger all search for now
        result = await generate_response(request.question, chat_history, final_filter, session_id=session_id,guardrail_enabled_output=guardrail_enabled_output)
        # print("resulttt", resNew)
        # result = await generate_answer_from_question(request.question, chat_history, final_filter, session_id=session_id)
        
        answer = result["answer"]
        sources = result["sources"]
        
        # Add to chat history (token counting happens automatically)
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
            "sources": sources,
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
    

@router.post("/query/raw")
async def get_raw_data(request: QuestionRequest):
    """
    Developer endpoint: Returns raw data from all sources without synthesis.
    """
    # Call the simple function
    raw_data = await fetch_raw_data(
        query=request.question
    )
    
    return raw_data