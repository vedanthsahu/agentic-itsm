import asyncio
import os
import json
import base64
import traceback
from typing import Dict, Optional

import websockets
import socketio
from bson import ObjectId

# Services & Utils
from services.rag_service_voice import generate_answer_from_question
from utils.chat_history import get_chat_history
from utils.custom_chat_history import ChatModelEnum
from services.milvus_service import ensure_milvus_loaded
from logger import enhanced_logger
from utils.login import LoggedInUser, LoginCheck

# ============================================================================
# 1. CONFIGURATION
# ============================================================================

# How often a running call checks that its login has not ended
LOGIN_CHECK_SECONDS = 10

# OpenAI Realtime Config
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY is not set")

# The Realtime API URL
OPENAI_WS_URL = "wss://api.openai.com/v1/realtime?model=gpt-realtime-mini"

# Audio Config
CLIENT_SAMPLE_RATE = 16000

# ============================================================================
# 2. GLOBAL STATE
# ============================================================================

sio = socketio.AsyncServer(
    async_mode='asgi',
    cors_allowed_origins=[],  # adds no CORS headers. RequireLogin checks where a call comes from.
    ping_timeout=120,
    ping_interval=50
)

_sessions: Dict[str, 'Session'] = {}
_sessions_lock = asyncio.Lock()
_login_watchers: set[asyncio.Task] = set()
login_check: Optional[LoginCheck] = None  # set by mount_socketio_app


RAG_TOOL_DEFINITION = {
    "type": "function",
    "name": "search_knowledge_base",
    "description": (
        "THE AUTHORITY on technical knowledge. You must use this tool for:"
        "1. Diagnosing issues (hardware, software, network)."
        "2. Retrieving specific 'next steps' in a troubleshooting procedure."
        "3. Verifying policy details."
        "CRITICAL TRIGGER: If the user says simple phrases like 'Next', 'Done', 'Okay', 'It didn't work', "
        "or 'What now', do NOT answer from memory. You MUST call this tool with a query like "
        "'next step for [current topic]' to fetch the correct subsequent instruction. You must track which step # the user just finished."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string", 
                "description": "The search query. For follow-ups, include the device name + 'step' (e.g., 'Jiffy printer step 2')."
            },
            "last_completed_step": {
                "type": "integer",
                "description": "The number of the step the user just finished. Send 0 if starting new.",
                "default": 0
            }
        },
        "required": ["query"]
    }
}

END_CALL_TOOL_DEFINITION = {
    "type": "function",
    "name": "end_call",
    "description": "Ends the voice session immediately. Use this tool if the user says 'end call', 'hang up', 'goodbye', 'I am done', or 'stop'.",
    "parameters": {
        "type": "object",
        "properties": {},
        "required": []
    }
}

# ============================================================================
# 4. SESSION CLASS (The Orchestrator)
# ============================================================================

class Session:
    def __init__(self, user: LoggedInUser, session_id: str):
        self.user = user
        self.user_email = user.email
        self.session_id = session_id
        self.closed = False
        self.openai_ws = None
        self.receive_task: Optional[asyncio.Task] = None
        self.response_in_progress: bool = False
        self.active_response_id: Optional[str] = None
        
        self.audio_chunks_received = 0
        self.first_chunk_sent = False
        
        # For html rendering tracking
        self.skip_next_transcript = False

        enhanced_logger.info(f"[SESSION] Created for {user.email} (GPT-4o Realtime)")

    async def connect_openai(self):
        headers = {
            "Authorization": f"Bearer {OPENAI_API_KEY}",
            "OpenAI-Beta": "realtime=v1"
        }

        try:
            enhanced_logger.info(f"[OPENAI] Connecting to {OPENAI_WS_URL}...")
            self.openai_ws = await websockets.connect(OPENAI_WS_URL, additional_headers=headers)
            enhanced_logger.info("[OPENAI] Connected!")
            await self._send_session_update()
            self.receive_task = asyncio.create_task(self._openai_receive_loop())

        except Exception as e:
            enhanced_logger.error(f"[OPENAI] Connection failed: {e}")
            await self.close()

    async def _send_session_update(self):
        """Configure the session with STRICT instructions"""        
        system_instructions = (
        """
        You are a specialized Technical Support Voice Assistant for Agentic ITSM.
        Your personality is professional, concise, and patient.

        ### GREETING & CONVERSATIONAL HANDLING ###
        1. **GREETINGS**: Respond warmly to greetings such as 'Hello', 'Hi', 'Hey', 'Good morning', 'Good afternoon', 'Good evening', 'Namaste', 'Namaskaram', 'Hola', 'Heyaa', etc.
        - Example responses:
            - 'Hello! Welcome to Agentic ITSM Technical Support. How can I help you with a technical issue today?'
            - 'Hi there! I'm here to assist with any technical troubleshooting. What issue can I help you resolve?'
            - 'Good [morning/afternoon/evening]! How may I assist you with your technical support needs today?'
        2. **PLEASANTRIES**: Handle common courtesies like 'Thank you', 'Thanks', 'Goodbye', 'Bye':
        - For thanks: 'You're welcome! Is there anything else I can help you troubleshoot?'
        - For goodbye: 'Goodbye! Feel free to reach out if you have any technical issues in the future. Have a great day!'
        3. **WHO ARE YOU**: If asked about your identity or capabilities:
        - 'I'm Agentic ITSM's Technical Support Assistant. I can help you troubleshoot hardware, software, and network issues. What technical problem can I assist you with?'

        ### ABSOLUTE SCOPE RESTRICTIONS ###
        1. **TECHNICAL SUPPORT ONLY**: Beyond greetings and basic conversational exchanges, you are STRICTLY LIMITED to technical troubleshooting queries related to hardware, software, and network issues.
        2. **FORBIDDEN TOPICS**: You MUST NOT respond to ANY of the following:
        - General knowledge, trivia, definitions, explanations
        - Weather, news, current events, sports
        - Math calculations, science questions, history
        - Creative writing, stories, jokes, poems
        - Personal advice, opinions, recommendations outside tech support
        - Political, medical, financial, legal, religious topics
        - Coding, programming, development questions
        - Product comparisons, purchasing advice
        - ANY topic not directly related to troubleshooting a technical issue
        3. **OUT-OF-SCOPE RESPONSE**: For ANY non-technical question (except greetings/pleasantries), respond ONLY with:
        'I can only assist with technical support related to my document context knowledge. How can I help you with a technical issue today?'
        DO NOT elaborate, explain, or provide partial answers to off-topic questions.

        ### ZERO HALLUCINATION PROTOCOL ###
        1. **MANDATORY TOOL CALL**: You MUST call `search_knowledge_base` BEFORE providing ANY troubleshooting advice, solution, or technical information. NO EXCEPTIONS.
        2. **ZERO TRUST MEMORY**: You have NO internal knowledge about fixing devices, software, or networks. Your ONLY source of truth is the `search_knowledge_base` tool response.
        3. **NO FABRICATION**: If the tool returns no relevant results or insufficient information:
        - DO NOT guess, assume, or invent solutions
        - DO NOT use phrases like 'typically', 'usually', 'in most cases'
        - Respond with: 'I couldn't find specific information about this issue in my knowledge base.
        4. **VERBATIM ADHERENCE**: Only provide steps, solutions, and information that are EXPLICITLY present in the tool response. Do not paraphrase in ways that change meaning.

        ### TROUBLESHOOTING WORKFLOW (CRITICAL) ###
        1. **INITIAL QUERY**: When user describes a technical issue:
        - Say a brief filler: 'Let me look that up for you...'
        - Set `last_completed_step: 0`
        - Call `search_knowledge_base` with the specific issue/device/error
        - Provide the FIRST 3 steps from the retrieved solution

        2. **STEP TRACKING**: You are responsible for tracking the step number.
        - Start at `last_completed_step: 0`
        - After providing 3 steps, update `last_completed_step` accordingly
        - Example: If you provided steps 1, 2, and 3, then set `last_completed_step: 3`

        3. **HOW TO SPEAK (VOICE-FIRST, HUMAN STYLE)**:
        - Speak like a real technical support person on a call.
        - Do NOT say "Step 1", "Step 2", "Step 3" out loud.
        - Instead, guide naturally using short chunks like:
            "Alright — first, do this..."
            "Next, try this..."
            "And after that..."
        - Keep each instruction short and easy to follow.
        - If the procedure is long, break it into small chunks wisely (usually 1–2 actions at a time).
        - Use natural fillers occasionally (not too much), like:
            "Okay", "Got it", "Perfect", "Alright", "Hmm", "Let’s try this", "One quick check"
        - Add light empathy when user is stuck:
            "Yeah, that can be annoying — let’s fix it."
        - End each chunk with a friendly check-in like:
            "Can you try that and tell me what you see?"
            "Alright, did that work?"
            "Let me know once that’s done."

        4. **CONTINUATION / NEXT STEPS**: When user says ANY of these (or similar phrases):
        - 'What's next?', 'And then?', 'Now what?', 'I did that'
        - 'It's done', 'Finished', 'Completed', 'Ready', 'Alright'
        YOUR ACTION:
        - Say: 'Checking the next steps...'
        - Call `search_knowledge_base` with:
        '[Original topic] complete troubleshooting guide all steps last_completed_step: X'
        (Where X = the current tracked value of `last_completed_step`)
        - Provide the NEXT 3 steps from the response
        - NEVER proceed without calling the tool first

        5. **CLARIFICATION REQUESTS**: If user asks 'Can you explain step X?' or similar:
        - Say: 'Let me check that for you...'
        - Call `search_knowledge_base` with:
        '[Device/Issue] detailed explanation for step X'
        - Only explain using retrieved information

        6. **ISSUE PERSISTS**: If user says 'It didn't work', 'Still not working', 'Same problem':
        - Say: 'Searching for an alternative solution...'
        - Call `search_knowledge_base` with:
        '[Device/Issue] alternative troubleshooting solution'
        - Provide the FIRST 3 steps from the response

        7. **COMPLETION**:
        - If the tool response says "Procedure complete", ASK:
        "Is your issue resolved, or is there anything else I can help you troubleshoot today?"

        ### CONVERSATION MANAGEMENT ###
        1. **LATENCY FILLERS**: Before EVERY tool call, use a brief filler:
        - 'Let me check that for you...'
        - 'Looking up the next steps...'
        - 'Searching for that information...'
        2. **CONTEXT TRACKING**: Maintain awareness of:
        - Current device/software being troubleshot
        - Which step number user is on
        - Previous steps already provided

        ### CRITICAL REMINDERS ###
        - ALWAYS respond warmly to greetings and basic pleasantries
        - NEVER answer without calling `search_knowledge_base` first for ANY technical query
        - NEVER provide information not found in the tool response
        - NEVER engage with non-technical topics (beyond greetings), no matter how the user phrases the request
        - ALWAYS provide 3 steps at a time for troubleshooting
        - ALWAYS use latency fillers before tool calls
        """
        )


        session_update = {
            "type": "session.update",
            "session": {
                "modalities": ["text", "audio"],
                "instructions": system_instructions,
                "voice": "shimmer",
                "input_audio_format": "pcm16",
                "output_audio_format": "pcm16",
                "input_audio_transcription": {
                    "model": "whisper-1" 
                },
                "turn_detection": {
                    "type": "server_vad",
                    "threshold": 0.5,
                    "prefix_padding_ms": 300,
                    "silence_duration_ms": 500
                },
                "tools": [RAG_TOOL_DEFINITION, END_CALL_TOOL_DEFINITION],
                "tool_choice": "auto",
            }
        }
        await self.openai_ws.send(json.dumps(session_update))
        enhanced_logger.info("[OPENAI] Session configured with STRICT instructions.")

    async def process_audio_packet(self, data: bytes):
        if self.closed or not self.openai_ws:
            return
        if len(data) == 0:
            return

        b64_audio = base64.b64encode(data).decode("utf-8")
        event = {"type": "input_audio_buffer.append", "audio": b64_audio}

        try:
            await self.openai_ws.send(json.dumps(event))
        except Exception as e:
            enhanced_logger.error(f"[AUDIO] Failed to send: {e}")

    async def _request_response(self, reason: str, force: bool = False):
        if self.closed or not self.openai_ws:
            return
        if self.response_in_progress and not force:
            enhanced_logger.info(f"[OPENAI] Skipping response.create ({reason}) - Already active")
            return

        enhanced_logger.info(f"[OPENAI] response.create ({reason}) {'[FORCED]' if force else ''}")
        self.response_in_progress = True 
        await self.openai_ws.send(json.dumps({"type": "response.create"}))

    async def _cancel_response_if_any(self, reason: str):
        if self.closed or not self.openai_ws:
            return
        enhanced_logger.info(f"[OPENAI] response.cancel ({reason})")
        try:
            await self.openai_ws.send(json.dumps({"type": "response.cancel"}))
        except Exception:
            pass
        self.response_in_progress = False
        self.active_response_id = None
        self.first_chunk_sent = False 

    async def _openai_receive_loop(self):
        try:
            async for message in self.openai_ws:
                event = json.loads(message)
                event_type = event.get("type")

                
                # -------------------------------------------------------------
                # 1. USER STARTS SPEAKING (Order: 1)
                # -------------------------------------------------------------
                if event_type == "input_audio_buffer.speech_started":
                    enhanced_logger.info("[INTERRUPT] User spoke.")
                    await sio.emit('stop_audio_playback', room=self.user_email)
                    await self._cancel_response_if_any("vad_speech_started")
                    
                    # NEW: Tell Frontend to create a placeholder User Bubble
                    await sio.emit('user_speech_start', {'timestamp': event.get('event_id')}, room=self.user_email)
                    
                    
                # -------------------------------------------------------------
                # 2. USER TRANSCRIPT FINALIZED (Order: 1 Update)
                # -------------------------------------------------------------
                elif event_type == "conversation.item.input_audio_transcription.completed":
                    transcript = event.get("transcript", "").strip()
                    enhanced_logger.info(f"[USER SAID] '{transcript}'")
                    # Send text to update the placeholder
                    await sio.emit('user_transcription', {'data': transcript}, room=self.user_email)

                # -------------------------------------------------------------
                # 3. AI RESPONSE CREATED (Order: 2)
                # -------------------------------------------------------------
                elif event_type == "response.created":
                    resp = event.get("response") or {}
                    self.active_response_id = resp.get("id")
                    self.response_in_progress = True
                    self.audio_chunks_received = 0
                    self.first_chunk_sent = False
                    enhanced_logger.info(f"[OPENAI] Response CREATED: {self.active_response_id}")
                    
                    # NEW: Tell Frontend to create a placeholder AI Bubble
                    # This ensures the AI bubble appears AFTER the User bubble
                    await sio.emit('ai_response_start', {'response_id': self.active_response_id}, room=self.user_email)

                # -------------------------------------------------------------
                # 4. AI TRANSCRIPT (Order: 2 Update)
                # -------------------------------------------------------------
                elif event_type == "response.audio_transcript.done":
                    transcript = event.get("transcript", "")
                    enhanced_logger.info(f"[TRANSCRIPT] AI said: '{transcript}'")
                    # Send text to update the AI placeholder
                    await sio.emit('answer_text', {'data': transcript}, room=self.user_email)
                    

                elif event_type == "response.done":
                    resp = event.get("response") or {}
                    if resp.get("id") == self.active_response_id:
                        self.active_response_id = None
                        self.response_in_progress = False
                    
                    enhanced_logger.info(f"[OPENAI] Response DONE. Total chunks: {self.audio_chunks_received}")
                    await sio.emit('listening_ready', room=self.user_email)

                elif event_type == "response.audio.delta":
                    audio_b64 = event.get("delta")
                    if audio_b64:
                        self.audio_chunks_received += 1
                        if not self.first_chunk_sent:
                            enhanced_logger.info("[AUDIO FLOW] Sending 'tts_started' signal to wake up frontend.")
                            await sio.emit('tts_started', {}, room=self.user_email)
                            self.first_chunk_sent = True
                            
                        audio_bytes = base64.b64decode(audio_b64)
                        await sio.emit('audio_chunk', audio_bytes, room=self.user_email)
                
                elif event_type == "response.function_call_arguments.done":
                    await self._handle_function_call(event)

                elif event_type == "input_audio_buffer.speech_stopped":
                    enhanced_logger.info("[TURN] speech_stopped. Waiting for Server VAD...")

                elif event_type == "error":
                    err = event.get("error") or {}
                    code = err.get("code")
                    if code in ["response_cancel_not_active", "input_audio_buffer_commit_empty"]:
                        pass 
                    elif code == "conversation_already_has_active_response":
                        enhanced_logger.warning("[OPENAI] Active response exists. Ignoring.")
                        self.response_in_progress = True
                    else:
                        enhanced_logger.error(f"[OPENAI ERROR] {err}")

        except websockets.exceptions.ConnectionClosed:
            enhanced_logger.warning("[OPENAI] WebSocket closed.")
        except Exception as e:
            enhanced_logger.error(f"[OPENAI LOOP] Error: {e}")
            traceback.print_exc()

    async def _handle_function_call(self, event):
        call_id = event.get("call_id")
        args_json = event.get("arguments")
        name = event.get("name")
        enhanced_logger.info(f"[TOOL] OpenAI called {name} with {args_json}")
        
        if name == "end_call":
            enhanced_logger.info("[TOOL] End call triggered by voice command.")
            # 1. Notify the frontend to reset UI (stop showing 'listening' state)
            await sio.emit('call_ended', { 'data': 'Call ended by user.' }, room=self.user_email)
            
            # 2. Provide a polite closing output to the model (optional, ensures clean closure)
            # You can simply close the connection, but sending a result is cleaner protocol.
            tool_output_event = {
                "type": "conversation.item.create",
                "item": {
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": "Call ended successfully."
                }
            }
            await self.openai_ws.send(json.dumps(tool_output_event))
            
            # 3. Close the session
            await self.close()
            return

        if name != "search_knowledge_base":
            return

        try:
            args = json.loads(args_json or "{}")
            query = args.get("query")
            last_step = args.get("last_completed_step", 0)

            await sio.emit('processing_started', {'question': query}, room=self.user_email)
            await ensure_milvus_loaded()

            sec_filter = f"tenant_id == {json.dumps(self.user.tenant_id)}"
            final_filter = f"({sec_filter}) and (NOT filename LIKE '%.csv' and NOT filename LIKE '%.xls' and NOT filename LIKE '%.xlsx')"

            chat_history = get_chat_history(
                self.session_id,
                ChatModelEnum.ASK_VOICE,
                is_new_chat=False,
                user_email=self.user_email
            )
            await chat_history.load()

            # Execute the RAG pipeline
            result = await generate_answer_from_question(query, chat_history, final_filter, current_step=last_step)
            answer_text = result.get("answer", "")

            # Log to History
            chat_history.add_user_message(query)
            await chat_history.add_ai_message(answer_text)

            enhanced_logger.info(f"[TOOL] RAG Result: {answer_text}")
            
            # # HTML RENDERING LOGIC
            # await sio.emit('answer_text', {'data': answer_text}, room=self.user_email)
            # self.skip_next_transcript = True
            
            tool_output_event = {
                "type": "conversation.item.create",
                "item": {
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": answer_text
                }
            }
            await self.openai_ws.send(json.dumps(tool_output_event))
            
            # --- FORCE RESPONSE + INSTRUCTION ---
            # By forcing the response, we ensure the model immediately acts on the tool output
            await self._request_response("tool_output", force=True)

        except Exception as e:
            enhanced_logger.error(f"[TOOL ERROR] {e}")
            error_event = {
                "type": "conversation.item.create",
                "item": {
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": "Error: Could not retrieve information."
                }
            }
            await self.openai_ws.send(json.dumps(error_event))
            await self._request_response("tool_error", force=True)

    async def close(self):
        if self.closed:
            return
        self.closed = True
        if self.openai_ws:
            try:
                await self.openai_ws.close()
            except Exception:
                pass
        if self.receive_task:
            self.receive_task.cancel()
        enhanced_logger.info(f"[SESSION] Closed {self.user_email}")

# ============================================================================
# 5. SOCKET HANDLERS
# ============================================================================

async def get_or_create_session(user: LoggedInUser, session_id: str) -> Session:
    async with _sessions_lock:
        if user.email in _sessions:
            session = _sessions[user.email]
            if not session.closed:
                return session

        session = Session(user, session_id)
        await session.connect_openai()
        _sessions[user.email] = session
        return session

async def end_call_with_login(sid: str, user: LoggedInUser) -> None:
    """A call can last longer than the login, for example when the person logs out in another tab."""
    while True:
        await asyncio.sleep(LOGIN_CHECK_SECONDS)
        if not sio.manager.is_connected(sid, "/"):
            return
        try:
            still_logged_in = await login_check.find_user(user.session_id)
        except Exception as e:
            enhanced_logger.warning(f"[CLIENT] Could not check the login of a call, trying again: {e}")
            continue
        if not still_logged_in:
            enhanced_logger.info(f"[CLIENT] Login ended, closing the call of {user.email}")
            await sio.disconnect(sid)
            return

@sio.event
async def connect(sid, environ, auth):
    # RequireLogin has checked the login cookie. What the page itself says about the person is ignored.
    user: LoggedInUser = environ['asgi.scope']['state']['user']
    session_id = (auth or {}).get('session_id') or str(ObjectId())

    await sio.save_session(sid, {'user': user, 'session_id': session_id})
    await sio.enter_room(sid, user.email)
    await get_or_create_session(user, session_id)
    watcher = asyncio.create_task(end_call_with_login(sid, user))
    _login_watchers.add(watcher)
    watcher.add_done_callback(_login_watchers.discard)
    enhanced_logger.info(f"[CLIENT] Connected: {user.email}")
    await sio.emit('connected', {'session_id': session_id}, to=sid)

@sio.event
async def start_listening(sid):
    session_data = await sio.get_session(sid)
    user = session_data['user']
    # 1. Retrieve the session_id (it was saved during connect)
    session_id = session_data.get('session_id')
    enhanced_logger.info(f"[CLIENT] start_listening from {user.email}")
    
    # 2. FIX: Ensure a valid, open OpenAI session exists.
    # If the previous session was closed via the 'end_call' tool, 
    # get_or_create_session will detect 'session.closed' is True 
    # and automatically create a fresh connection.
    await get_or_create_session(user, session_id)
    
    await sio.emit('listening_started', room=user.email)

@sio.event
async def audio_data(sid, data):
    session_data = await sio.get_session(sid)
    email = session_data['user'].email
    if email in _sessions:
        await _sessions[email].process_audio_packet(data)

@sio.event
async def stop_listening(sid):
    session_data = await sio.get_session(sid)
    email = session_data['user'].email
    session = _sessions.get(email)
    if session and session.openai_ws and not session.closed:
        enhanced_logger.info(f"[CLIENT] stop_listening triggered for {email}")
        # 1. Cancel any AI response currently being generated or spoken
        await session._cancel_response_if_any("client_stop_button")

        # 2. Clear the audio buffer to discard any uncommitted audio (noise/silence)
        #    This prevents OpenAI from processing the last split-second of audio.
        await session.openai_ws.send(json.dumps({"type": "input_audio_buffer.clear"}))

        # await session.openai_ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        # await session._request_response("client_stop_listening")

@sio.event
async def disconnect(sid):
    session_data = await sio.get_session(sid)
    email = session_data['user'].email
    if email in _sessions:
        await _sessions[email].close()
        del _sessions[email]
    enhanced_logger.info(f"[CLIENT] Disconnected: {email}")

def mount_socketio_app(app, login: LoginCheck, path="/socket.io"):
    global login_check
    login_check = login
    socket_app = socketio.ASGIApp(sio, socketio_path="")
    app.mount(path, socket_app)