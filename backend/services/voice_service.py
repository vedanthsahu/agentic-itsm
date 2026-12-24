import asyncio
import requests
import base64
import os
from fastapi import UploadFile
from bson import ObjectId

# from services.rag_service import generate_answer_from_question
from services.rag_service_voice import generate_answer_from_question
from utils.chat_history import get_chat_history
from utils.custom_chat_history import ChatModelEnum
from services.milvus_service import ensure_milvus_loaded
from logger import enhanced_logger, log_execution_time
from config import config

@log_execution_time(logger_method='info')
async def transcribe_audio(file: UploadFile):
    """Transcribe audio using Deepgram API."""
    enhanced_logger.info(f"Transcribing audio file: {file.filename}")
    try:
        audio_bytes = await file.read()
        response = await asyncio.to_thread(
            requests.post,
            "https://api.deepgram.com/v1/listen",
            headers={
                "Authorization": f"Token {config.DEEPGRAM_API_KEY}",
                "Content-Type": file.content_type,
            },
            data=audio_bytes
        )
        response.raise_for_status()
        dg_json = response.json()
        transcript = dg_json['results']['channels'][0]['alternatives'][0]['transcript']
        enhanced_logger.info(f"Successfully transcribed audio file: {file.filename}")
        return transcript
    except Exception as e:
        enhanced_logger.exception(f"Failed to transcribe audio file: {file.filename}", exc_info=e)
        raise

@log_execution_time(logger_method='info')
async def voice_search_question(question: str, session_id: str = None):
    """Handle voice search question with TTS response."""
    enhanced_logger.info(f"Performing voice search for question: '{question}'")
    try:
        # Ensure Milvus is loaded (will only load if necessary)
        await ensure_milvus_loaded()
        
        # Generate or use session_id
        session_id = session_id or str(ObjectId())
        
        # Get chat history for this session (default to ASK model_enum)
        # Note: user_email not available in this function, will use defaults
        chat_history = get_chat_history(session_id, ChatModelEnum.ASK.value, is_new_chat=False, user_email=None)
        await chat_history.load()
        
        # Generate answer with chat history
        result = await generate_answer_from_question(question, chat_history, "")
        answer = result["answer"]
        
        # Add the current interaction to chat history
        chat_history.add_user_message(question)
        await chat_history.add_ai_message(answer)
        
        # Deepgram TTS
        enhanced_logger.info("Generating TTS audio for the answer.")
        tts_response = await asyncio.to_thread(
            requests.post,
            "https://api.deepgram.com/v1/speak",
            headers={
                "Authorization": f"Token {config.DEEPGRAM_API_KEY}",
                "Content-Type": "application/json",
                "Accept": "audio/mpeg"
            },
            json={
                "text": answer
            }
        )
        tts_response.raise_for_status()
        
        audio_base64 = base64.b64encode(tts_response.content).decode('utf-8')
        enhanced_logger.info("Successfully generated and encoded TTS audio.")
        return {"answer": answer, "audio_base64": audio_base64, "session_id": session_id}
    except Exception as e:
        enhanced_logger.exception("Failed during voice search.", exc_info=e)
        raise
