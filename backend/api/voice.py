from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from bson import ObjectId
import requests
import base64
import os

from services.voice_service import transcribe_audio, voice_search_question
from utils.database import get_database
from logger import enhanced_logger, log_execution_time
from utils.login import LoggedInUser, current_user

router = APIRouter()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")

@router.post("/transcribe")
@log_execution_time(logger_method='info')
async def transcribe_audio_endpoint(file: UploadFile = File(...)):
    """Transcribe audio using Deepgram API."""
    enhanced_logger.info(f"Request received to transcribe audio file: {file.filename}")
    try:
        transcript = await transcribe_audio(file)
        enhanced_logger.info(f"Successfully transcribed audio file: {file.filename}")
        return {"transcript": transcript}
    except Exception as e:
        enhanced_logger.exception(
            "Audio transcription failed",
            exc_info=e,
            extra_data={"filename": file.filename if file else "unknown"}
        )
        raise HTTPException(status_code=500, detail=f"Audio transcription failed: {str(e)}")

@router.post("/voice-search")
@log_execution_time(logger_method='info')
async def voice_search_question_endpoint(payload: dict, user: LoggedInUser = Depends(current_user)):
    """Handle voice search question with TTS response."""
    question = payload.get("question")
    session_id = payload.get("session_id")
    enhanced_logger.info(f"Request received for voice search with question: '{question}' for session_id: {session_id}")
    
    try:
        if not question:
            enhanced_logger.warning("Voice search request missing question.")
            return JSONResponse(status_code=400, content={"error": "Missing question"})
        
        result = await voice_search_question(question, session_id, user.email)
        enhanced_logger.info(f"Successfully completed voice search for session_id: {session_id}")
        return result
    except HTTPException:
        raise
    except Exception as e:
        enhanced_logger.exception(
            "Voice search failed",
            exc_info=e,
            extra_data={"question": question, "session_id": session_id}
        )
        raise HTTPException(status_code=500, detail=f"Voice search failed: {str(e)}")
    


@router.websocket("/ws-test")
async def websocket_test_endpoint(websocket: WebSocket):
    """A simple websocket endpoint for testing the server setup."""
    await websocket.accept()
    await websocket.send_text("Connection successful!")
    await websocket.close()
