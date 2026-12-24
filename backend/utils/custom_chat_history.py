import datetime
from typing import List, Dict, Any, Optional
from langchain_core.chat_history import BaseChatMessageHistory
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from bson import ObjectId
from logger import enhanced_logger
from config import config
from utils.token_counter import count_tokens
from utils.database import get_database
from enum import Enum


class ChatModelEnum(str, Enum):
    """Enum for different chat model endpoints. Each endpoint maintains separate chat history."""
    ASK = "ask"  # /ask endpoint
    QUERY = "query"  # /query endpoint
    ASK_SNOW = "ask_snow"  # /asksnow endpoint
    ASK_SNOW_OFFLINE = "ask_snow_offline"  # /asksnowoffline endpoint
    ASK_SNOW_LIVE = "ask_snow_live"  # /asksnowlive endpoint
    ASK_GRAPH = "ask_graph"  # /ask_graph endpoint
    ASK_VOICE = "ask_voice"  # /listen endpoint (voice/Socket.IO)
    ASK_CONFLUENCE = "ask_confluence"  # /confluence/query endpoint


class CustomMongoDBChatMessageHistory(BaseChatMessageHistory):
    """
    Chat message history that stores multiple conversation threads per model in MongoDB.
    Supports `is_new_chat` flag to start a new sub-conversation (array inside array).
    
    Uses the shared MongoDB connection from utils/database.py to avoid creating
    new connections per request (which would cause connection pool exhaustion).
    """

    def __init__(self, session_id: str, model_enum: ChatModelEnum = ChatModelEnum.ASK, is_new_chat: bool = False, user_email: Optional[str] = None):
        self.session_id = session_id
        self.model_enum = model_enum.value
        self.is_new_chat = is_new_chat
        self.user_email = user_email

        # Use shared database connection instead of creating new client per request
        db = get_database()
        self.collection = db[config.CHAT_HISTORY_COLLECTION]

        self._pending_turn: Optional[Dict[str, Any]] = None
        self._messages: List[BaseMessage] = []
        
        # Will be fetched from user collection when load() is called
        self._tenant_id: Optional[str] = None
        self._user_id: Optional[str] = None

    async def load(self) -> None:
        """
        Loads chat history into memory.
        If `is_new_chat=True`, creates a new empty sub-chat for this model.
        """
        # Fetch user information if user_email is provided
        if self.user_email and (self._tenant_id is None or self._user_id is None):
            await self._fetch_user_info()
        
        session_doc = await self.collection.find_one({"session_id": self.session_id})
        now = datetime.datetime.utcnow()

        # If session does not exist, create with base structure
        if not session_doc:
            enhanced_logger.info(f"[CHAT] Creating new session doc for {self.session_id}")
            precreate_conversations = {
                "ask": [],
                "ask_snow": [],
                "ask_snow_offline": [],
                "ask_snow_live": [],
                "ask_graph": [],
                "ask_voice": [],
                "ask_confluence": []
            }
            
            # Use fetched tenant_id and user_id, or defaults if not available
            tenant_id = self._tenant_id or "default"
            # user_id = self._user_id
            user_id = self.user_email
            
            await self.collection.insert_one({
                "_id": ObjectId(),
                "session_id": self.session_id,
                "conversation": precreate_conversations,
                "created_at": now,
                "tenant_id": tenant_id,
                "updated_at": now,
                "user_id": user_id,
            })
            enhanced_logger.info(f"[CHAT] Created session with tenant_id={tenant_id}, user_id={user_id}")
            session_doc = await self.collection.find_one({"session_id": self.session_id})

        model_conversation = session_doc["conversation"].get(self.model_enum, [])

        # Handle new chat scenario → push an empty list (new sub-chat)
        if self.is_new_chat or not model_conversation:
            enhanced_logger.info(f"[CHAT] Starting new chat for {self.model_enum}, session={self.session_id}")
            await self.collection.update_one(
                {"session_id": self.session_id},
                {"$push": {f"conversation.{self.model_enum}": []}, "$set": {"updated_at": now}}
            )
            self._messages = []
            return

        # Load the last chat (most recent subarray)
        last_chat_index = len(model_conversation) - 1
        last_chat_turns = model_conversation[last_chat_index]

        history: List[BaseMessage] = []
        for turn in last_chat_turns:
            if "prompt" in turn and "req_content" in turn["prompt"]:
                history.append(HumanMessage(content=turn["prompt"]["req_content"]))
            if "response" in turn and "res_content" in turn["response"]:
                history.append(AIMessage(content=turn["response"]["res_content"]))

        self._messages = history

    @property
    def messages(self) -> List[BaseMessage]:
        """Return in-memory messages. Must call load() before accessing."""
        if not self._messages:
            enhanced_logger.debug("Accessing .messages without calling load() first, or history is empty.")
        return self._messages

    def add_user_message(self, message: str, vector_search_query: Optional[str] = None) -> str:
        """Temporarily store the user's message and generate a unique prompt_id."""
        prompt_id = str(ObjectId())
        user_tokens = count_tokens(message, config.LLM_MODEL)

        self._pending_turn = {
            "prompt_id": prompt_id,
            "prompt": {
                "req_content": message,
                "vector_search_query": vector_search_query,
                "input_type": "text",
                "file": None,
                "req_tokens_used": user_tokens,
                "model_name": config.LLM_MODEL,
                "req_processing_time": None,
                "moderation": {"flagged": None, "confidence": None}
            }
        }
        return prompt_id

    async def add_ai_message(self, message: str, processing_time: Optional[float] = None) -> None:
        """Adds a conversation turn (user + AI response) to the most recent chat array."""
        if self._pending_turn is None:
            enhanced_logger.warning("Attempted to add an AI message without a preceding user message.")
            return

        ai_tokens = count_tokens(message, config.LLM_MODEL)
        conversation_turn = self._pending_turn
        conversation_turn["response"] = {
            "res_content": message,
            "res_tokens_used": ai_tokens,
            "res_processing_time": processing_time,
            "response_feedback": None,
            "response_category": None,
            "response_comments": None,
            "metadata": None
        }

        now = datetime.datetime.utcnow()

        # Fetch doc to determine latest chat index
        session_doc = await self.collection.find_one({"session_id": self.session_id})
        model_conversation = session_doc["conversation"].get(self.model_enum, [])

        # If no chat array exists, create one
        if not model_conversation:
            enhanced_logger.info(f"[CHAT] No existing chat found for {self.model_enum}, creating first sub-chat")
            await self.collection.update_one(
                {"session_id": self.session_id},
                {"$push": {f"conversation.{self.model_enum}": []}}
            )
            model_conversation = [[]]

        # Determine latest chat index
        latest_chat_index = len(model_conversation) - 1
        conversation_field = f"conversation.{self.model_enum}.{latest_chat_index}"

        # Push message turn into latest chat
        await self.collection.update_one(
            {"session_id": self.session_id},
            {"$push": {conversation_field: conversation_turn}, "$set": {"updated_at": now}}
        )

        self._pending_turn = None

    async def _fetch_user_info(self) -> None:
        """Fetch tenant_id and user_id from user collection using user_email."""
        if not self.user_email:
            enhanced_logger.warning(f"[CHAT] No user_email provided, using defaults")
            return
        
        try:
            db = get_database()
            user_doc = await db["users"].find_one({"user_email": self.user_email})
            
            if user_doc:
                self._tenant_id = user_doc.get("tenant_id")
                self._user_id = user_doc.get("user_id")
                enhanced_logger.info(f"[CHAT] Fetched user info for {self.user_email}: tenant_id={self._tenant_id}, user_id={self._user_id}")
            else:
                enhanced_logger.warning(f"[CHAT] User not found for email {self.user_email}, using defaults")
        except Exception as e:
            enhanced_logger.exception(f"[CHAT] Error fetching user info for {self.user_email}: {e}")
            # Continue with defaults if fetch fails
    
    async def clear(self) -> None:
        """Clear entire session document from MongoDB."""
        await self.collection.delete_one({"session_id": self.session_id})
