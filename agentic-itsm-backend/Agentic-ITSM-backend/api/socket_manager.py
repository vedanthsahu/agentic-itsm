# FILE: api/socket_manager.py

import socketio
from typing import Dict, List
import asyncio
import json
from logger import enhanced_logger
from bson import ObjectId
from services.rag_service import generate_answer_from_question
from utils.chat_history import get_chat_history
from utils.custom_chat_history import ChatModelEnum
from services.milvus_service import ensure_milvus_loaded
from deepgram import AsyncDeepgramClient
from deepgram.core.events import EventType
from deepgram.extensions.types.sockets import ListenV1SocketClientResponse
from config import config

# --- Server Setup ---
sio = socketio.AsyncServer(async_mode='asgi', cors_allowed_origins='*', logger=True, engineio_logger=False)
user_rooms: Dict[str, List[str]] = {}
session_metadata: Dict[str, dict] = {}
audio_queues: Dict[str, asyncio.Queue] = {}
deepgram_tasks: Dict[str, asyncio.Task] = {}
session_state: Dict[str, dict] = {}  # Track conversation state per session
deepgram_client = AsyncDeepgramClient(api_key=config.DEEPGRAM_API_KEY) if config.DEEPGRAM_API_KEY else None

# --- Event Handlers ---
@sio.event
async def connect(sid, environ):
    enhanced_logger.info(f"Socket.IO client connected: {sid}")

@sio.event
async def join_room(sid, data):
    user_id = data.get('user_id')
    if not user_id: 
        return await sio.emit('error', {'message': 'user_id is required'}, room=sid)
    session_id = data.get('session_id') or str(ObjectId())
    session_metadata[sid] = {
        'user_id': user_id, 
        'user_email': data.get('user_email', 'unknown'), 
        'session_id': session_id
    }
    await sio.enter_room(sid, user_id)
    user_rooms.setdefault(user_id, []).append(sid)
    await sio.emit('room_joined', {
        'user_id': user_id, 
        'session_id': session_id, 
        'sid': sid, 
        'total_connections': len(user_rooms[user_id])
    }, room=sid)

@sio.event
async def start_listening(sid, data):
    if not deepgram_client: 
        return await sio.emit('error', {'message': 'Deepgram not configured'}, room=sid)
    if sid in deepgram_tasks: 
        enhanced_logger.info(f"Deepgram already running for {sid}, ignoring duplicate start")
        return
    
    enhanced_logger.info(f"Starting seamless Deepgram listener for sid: {sid}")
    audio_queues[sid] = asyncio.Queue()
    session_state[sid] = {
        'is_listening': True,
        'stop_requested': False
    }
    deepgram_tasks[sid] = asyncio.create_task(run_seamless_deepgram_processor(sid))
    await sio.emit('listening_started', {}, room=sid)

@sio.event
async def audio_data(sid, data):
    if sid in audio_queues:
        await audio_queues[sid].put(data)

@sio.event
async def stop_listening(sid, data=None):
    if sid in session_state:
        enhanced_logger.info(f"Stop listening requested for {sid}")
        session_state[sid]['stop_requested'] = True
        session_state[sid]['is_listening'] = False
    
    if sid in deepgram_tasks:
        task = deepgram_tasks.pop(sid, None)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        
        if sid in audio_queues:
            try:
                await audio_queues[sid].put(None)
            except:
                pass
        
        await sio.emit('listening_stopped', {}, room=sid)

@sio.event
async def force_finalize(sid, data):
    """Event to force finalization of current transcript"""
    if sid in audio_queues:
        enhanced_logger.info(f"Force finalizing transcript for sid: {sid}")
        await audio_queues[sid].put("FORCE_FINALIZE")

async def run_seamless_deepgram_processor(sid: str):
    """Seamless conversation processor - maintains connection across multiple Q&A cycles"""
    keepalive_task = None
    listen_task = None
    connection_closed = False
    
    try:
        enhanced_logger.info(f"--- Starting SEAMLESS Deepgram Processor for sid: {sid} ---")

        if not deepgram_client:
            enhanced_logger.critical("DEEPGRAM PROCESSOR FAILED: deepgram_client is None")
            return

        audio_queue = audio_queues.get(sid)
        if not audio_queue:
            enhanced_logger.error(f"DEEPGRAM PROCESSOR FAILED: No audio queue for {sid}")
            return
        
        deepgram_connection = deepgram_client.listen.v1.with_raw_response
        
        async def on_close():
            nonlocal connection_closed
            enhanced_logger.info(f"Deepgram connection closed for sid: {sid}")
            connection_closed = True
        
        async def on_error(error):
            enhanced_logger.error(f"Deepgram error for sid: {sid}: {error}")
        
        # Connect to Deepgram ONCE for the entire session
        async with deepgram_connection.connect(
            model="nova-2",
            language="en-US",
            smart_format=True,
            endpointing=500,
            interim_results=True,
            utterance_end_ms=1500
        ) as dg_socket:
            enhanced_logger.info(f"Deepgram connection established for seamless conversation: {sid}")
            
            # Register event handlers
            dg_socket.on(EventType.OPEN, 
                lambda _: enhanced_logger.info(f"Deepgram opened for {sid}"))
            dg_socket.on(EventType.CLOSE, on_close)
            dg_socket.on(EventType.ERROR, on_error)
            
            # Start listening task
            listen_task = asyncio.create_task(dg_socket.start_listening())
            
            # Start keepalive task
            async def keepalive_sender():
                try:
                    while not connection_closed:
                        await dg_socket._websocket.send(json.dumps({"type": "KeepAlive"}))
                        await asyncio.sleep(8)
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    enhanced_logger.error(f"Keepalive error for {sid}: {e}",exc_info=True)
            
            keepalive_task = asyncio.create_task(keepalive_sender())
            
            # Main conversation loop - process multiple Q&A cycles
            conversation_count = 0
            while not connection_closed and session_state.get(sid, {}).get('is_listening', False):
                conversation_count += 1
                enhanced_logger.info(f"=== Starting conversation cycle #{conversation_count} for {sid} ===")
                
                # Process one question-answer cycle
                await process_single_conversation_cycle(sid, dg_socket, audio_queue)
                
                # Check if user requested stop
                if session_state.get(sid, {}).get('stop_requested', False):
                    enhanced_logger.info(f"Stop requested, ending seamless conversation for {sid}")
                    break
                
                # Brief pause between cycles to allow for cleanup
                await asyncio.sleep(0.1)
                
                enhanced_logger.info(f"=== Ready for next question (cycle #{conversation_count + 1}) for {sid} ===")
            
            enhanced_logger.info(f"Seamless conversation ended after {conversation_count} cycles for {sid}")
    
    except asyncio.CancelledError:
        enhanced_logger.info(f"Seamless processor task cancelled for {sid}")
    except Exception as e:
        enhanced_logger.exception(f"FATAL ERROR in seamless processor for {sid}: {e}")
    finally:
        # Cleanup tasks
        for task, name in [(keepalive_task, "keepalive"), (listen_task, "listen")]:
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    enhanced_logger.error(f"Error cancelling {name} task: {e}",exc_info=True)
        
        # Cleanup resources
        if sid in audio_queues:
            del audio_queues[sid]
        if sid in deepgram_tasks:
            del deepgram_tasks[sid]
        if sid in session_state:
            del session_state[sid]
        
        enhanced_logger.info(f"Cleaned up seamless Deepgram processor for {sid}")

async def process_single_conversation_cycle(sid: str, dg_socket, audio_queue):
    """Process a single question-answer cycle within the seamless conversation"""
    silence_monitor_task = None
    final_transcript = None
    last_interim_transcript = None
    last_transcript_time = None
    last_audio_time = None
    processing_started = False
    rag_complete = asyncio.Event()  # Signal when RAG+TTS is complete
    
    try:
        async def monitor_silence():
            """Monitor for silence and force finalization"""
            nonlocal last_transcript_time, last_audio_time, last_interim_transcript
            
            await asyncio.sleep(1.0)  # Initial delay
            
            while not final_transcript and not processing_started:
                try:
                    await asyncio.sleep(0.5)
                    
                    current_time = asyncio.get_event_loop().time()
                    
                    if last_interim_transcript and len(last_interim_transcript.strip()) > 3:
                        audio_silence = last_audio_time and (current_time - last_audio_time > 2.0)
                        transcript_silence = last_transcript_time and (current_time - last_transcript_time > 2.0)
                        
                        if audio_silence or transcript_silence:
                            enhanced_logger.info(
                                f"[SILENCE DETECTED] Cycle finalization for {sid}"
                            )
                            await audio_queue.put("FORCE_FINALIZE")
                            break
                            
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    enhanced_logger.error(f"Error in silence monitor: {e}",exc_info=True)
                    break
        
        async def on_message(result: ListenV1SocketClientResponse, **kwargs) -> None:
            nonlocal final_transcript, last_interim_transcript, last_transcript_time, processing_started
            
            if processing_started:  # Ignore messages after we start processing
                return
            
            if not (hasattr(result, "channel") and hasattr(result.channel, "alternatives") 
                    and result.channel.alternatives):
                return

            transcript = result.channel.alternatives[0].transcript
            if not transcript:
                return

            is_speech_final = getattr(result, "speech_final", False)
            
            enhanced_logger.info(
                f"[TRANSCRIPT] '{transcript}' (speech_final={is_speech_final}) for sid: {sid}"
            )
            
            last_transcript_time = asyncio.get_event_loop().time()
            last_interim_transcript = transcript
            
            await sio.emit('interim_transcript', {'transcript': transcript}, room=sid)
            
            if is_speech_final and not processing_started:
                processing_started = True
                enhanced_logger.info(f"[SPEECH FINAL] Processing in cycle: '{transcript}' for {sid}")
                final_transcript = transcript
                await sio.emit('transcript_final', {'transcript': transcript}, room=sid)
                
                # Process and wait for completion
                await process_question_with_completion(sid, transcript, rag_complete)
        
        # Register message handler for this cycle
        dg_socket.on(EventType.MESSAGE, on_message)
        
        # Start silence monitoring
        silence_monitor_task = asyncio.create_task(monitor_silence())
        
        # Process audio until we have a final transcript and RAG is complete
        while not final_transcript or not rag_complete.is_set():
            try:
                audio_chunk = await asyncio.wait_for(audio_queue.get(), timeout=5.0)
                
                last_audio_time = asyncio.get_event_loop().time()
                
                if audio_chunk == "FORCE_FINALIZE":
                    enhanced_logger.info(f"[FORCE FINALIZE] in cycle for {sid}")
                    if last_interim_transcript and len(last_interim_transcript.strip()) > 0 and not processing_started:
                        processing_started = True
                        final_transcript = last_interim_transcript
                        await sio.emit('transcript_final', 
                            {'transcript': last_interim_transcript}, room=sid)
                        await process_question_with_completion(sid, last_interim_transcript, rag_complete)
                    continue
                
                if audio_chunk is None:
                    enhanced_logger.info(f"[STOP SIGNAL] in cycle for {sid}")
                    break
                
                # Only send audio if we haven't started processing yet
                if not processing_started:
                    await dg_socket._websocket.send(audio_chunk)
                
                # If we have final transcript, wait for RAG to complete
                if final_transcript and not rag_complete.is_set():
                    await asyncio.wait_for(rag_complete.wait(), timeout=0.1)
                    if rag_complete.is_set():
                        break
                
            except asyncio.TimeoutError:
                # Check if RAG is complete
                if final_transcript and rag_complete.is_set():
                    break
                continue
                
            except asyncio.CancelledError:
                break
                
            except Exception as e:
                enhanced_logger.error(f"Error in cycle audio processing for {sid}: {e}",exc_info=True)
                break
        
        enhanced_logger.info(f"Conversation cycle completed for {sid}")
        
    finally:
        # Cleanup cycle-specific tasks
        if silence_monitor_task and not silence_monitor_task.done():
            silence_monitor_task.cancel()
            try:
                await silence_monitor_task
            except asyncio.CancelledError:
                pass

async def process_question_with_completion(sid: str, question: str, completion_event: asyncio.Event):
    """Process question and signal completion"""
    try:
        await process_question_internal(sid, question)
    finally:
        completion_event.set()

async def process_question_internal(sid: str, question: str):
    if sid not in session_metadata:
        return
    
    metadata = session_metadata[sid]
    enhanced_logger.info(f"[RAG START] Processing: '{question}' for {sid}")
    await sio.emit('processing_started', {'question': question}, room=sid)
    
    try:
        await ensure_milvus_loaded()
        # Use ASK as default model_enum, get user_email from metadata
        user_email = metadata.get('user_email')
        chat_history = get_chat_history(metadata['session_id'], ChatModelEnum.ASK.value, is_new_chat=False, user_email=user_email)
        await chat_history.load()
        
        result_rag = await generate_answer_from_question(question, chat_history, "")
        answer = result_rag["answer"]
        
        chat_history.add_user_message(question)
        await chat_history.add_ai_message(answer)
        
        enhanced_logger.info(f"[RAG COMPLETE] Answer for {sid}: '{answer[:100]}...'")
        await sio.emit('answer_generated', {'answer': answer, 'question': question}, room=sid)
        
        # Generate TTS response
        await generate_tts(sid, answer)
        
        # Signal ready for next question
        await sio.emit('ready_for_next_question', {}, room=sid)
        
    except Exception as e:
        enhanced_logger.error(f"[RAG ERROR] Error for {sid}: {e}",exc_info=True)
        await sio.emit('error', {'message': 'Error processing your question'}, room=sid)

async def generate_tts(sid: str, text: str):
    if not deepgram_client:
        return await sio.emit('tts_error', 
            {'message': 'TTS service not configured.'}, room=sid)
    
    if not text or not text.strip():
        return await sio.emit('tts_finished', {}, room=sid)
    
    enhanced_logger.info(f"[TTS START] Generating for {sid}")
    await sio.emit('tts_started', {}, room=sid)
    
    try:
        audio_stream = deepgram_client.speak.v1.audio.generate(
            text=text,
            model="aura-asteria-en",
            encoding="linear16",
            sample_rate=24000,
            container="wav"
        )
        
        async for chunk in audio_stream:
            if chunk:
                await sio.emit('audio_chunk', chunk, room=sid)
        
        enhanced_logger.info(f"[TTS COMPLETE] Finished for {sid}")
        
    except Exception as e:
        enhanced_logger.error(f"[TTS ERROR] Error for {sid}: {e}",exc_info=True)
        await sio.emit('tts_error', {'message': str(e)}, room=sid)
    finally:
        await sio.emit('tts_finished', {}, room=sid)

@sio.event
async def disconnect(sid):
    await stop_listening(sid)
    if sid in session_metadata:
        user_id = session_metadata[sid]['user_id']
        del session_metadata[sid]
        if user_id in user_rooms:
            if sid in user_rooms[user_id]:
                user_rooms[user_id].remove(sid)
            if not user_rooms[user_id]:
                del user_rooms[user_id]
    enhanced_logger.info(f"Client {sid} disconnected and cleaned up.")

def get_room_stats():
    return {
        'total_rooms': len(user_rooms),
        'total_connections': sum(len(sids) for sids in user_rooms.values())
    }