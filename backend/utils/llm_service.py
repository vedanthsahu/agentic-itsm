import os
from langchain_openai import ChatOpenAI
from logger import enhanced_logger
from config import config

# Global LLM instance
llm_instance = None

def get_llm():
    """Get the ChatOpenAI LLM instance."""
    global llm_instance
    if llm_instance is None:
        enhanced_logger.info("Initializing ChatOpenAI LLM...")
        try:
            llm_instance = ChatOpenAI(
                model=config.LLM_MODEL,  
                temperature=config.LLM_TEMPERATURE,
                max_tokens=None,
                timeout=None,
                max_retries=config.LLM_MAX_RETRIES,
                api_key=config.OPENAI_API_KEY
            )
            enhanced_logger.info("ChatOpenAI LLM initialized.")
        except Exception as e:
            enhanced_logger.exception("Failed to initialize ChatOpenAI LLM.", exc_info=e)
            raise
    return llm_instance
