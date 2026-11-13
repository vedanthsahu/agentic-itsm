from logger import enhanced_logger
from utils.custom_chat_history import CustomMongoDBChatMessageHistory, ChatModelEnum
from typing import Union

def get_chat_history(session_id: str, model_enum: Union[str, ChatModelEnum], is_new_chat: bool = False, user_email: str = None) -> CustomMongoDBChatMessageHistory:
    """
    Initialize or retrieve chat history for a session using the custom handler.

    Args:
        session_id (str): The session identifier.
        model_enum (str): The model enum (e.g., 'ask', 'ask_snow', 'ask_graph').
        is_new_chat (bool): Whether this should start a fresh chat (frontend-controlled flag).
        user_email (str, optional): The user email to fetch tenant_id and user_id from user collection.
    """
    enhanced_logger.debug(
        f"Getting chat history for session_id: {session_id}, model_enum: {model_enum}, is_new_chat: {is_new_chat}, user_email: {user_email}"
    )
    try:
        # Convert string to enum if needed (CustomMongoDBChatMessageHistory expects ChatModelEnum)
        if isinstance(model_enum, ChatModelEnum):
            model_enum_to_pass = model_enum
        elif isinstance(model_enum, str):
            # Try to convert string to enum
            try:
                # Normalize string: replace hyphens with underscores, uppercase
                normalized = model_enum.upper().replace("-", "_")
                model_enum_to_pass = ChatModelEnum[normalized]
            except (KeyError, AttributeError):
                # If conversion fails, default to ASK
                enhanced_logger.warning(f"Unknown model_enum '{model_enum}', defaulting to ASK")
                model_enum_to_pass = ChatModelEnum.ASK
        else:
            # Default to ASK for any other type
            enhanced_logger.warning(f"Invalid model_enum type '{type(model_enum)}', defaulting to ASK")
            model_enum_to_pass = ChatModelEnum.ASK
        
        # Instantiate our new custom class with is_new_chat support
        history = CustomMongoDBChatMessageHistory(
            session_id=session_id,
            model_enum=model_enum_to_pass,
            is_new_chat=is_new_chat,  # new parameter passed
            user_email=user_email  # user email for fetching tenant_id and user_id
        )
        enhanced_logger.debug(
            f"Successfully initialized custom chat history for session_id={session_id}, model_enum={model_enum}, is_new_chat={is_new_chat}, user_email={user_email}"
        )
        return history
    except Exception as e:
        enhanced_logger.exception(
            f"Failed to get chat history for session_id: {session_id}", exc_info=e
        )
        raise
