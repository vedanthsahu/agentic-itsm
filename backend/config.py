import os
from typing import Optional
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class Config:
    """Centralized configuration class for the Agentic ITSM application."""
    
    # Database Configuration
    MONGO_DETAILS: str = os.getenv("MONGO_DETAILS", "mongodb://localhost:27017")
    DB_NAME: str = os.getenv("DB_NAME", "agentic_itsm")
    
    # Login. The admin API signs logins with the private key; this API only checks them.
    LOGIN_PUBLIC_KEY: str = os.getenv("LOGIN_PUBLIC_KEY", "").strip()
    # The address people open in the browser. The same value as in frontend/server/.env
    APP_URL: str = os.getenv("APP_URL") or "http://localhost:4200"
    # Lets a log forwarder create incidents without a login. Empty = nobody can.
    LOG_INGEST_KEY: str = os.getenv("LOG_INGEST_KEY", "").strip()

    # API Keys
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    DEEPGRAM_API_KEY: str = os.getenv("DEEPGRAM_API_KEY", "")
    
    # Milvus Configuration
    MILVUS_HOST: str = os.getenv("MILVUS_HOST", "localhost")
    MILVUS_PORT: int = int(os.getenv("MILVUS_PORT", "19530"))
    MILVUS_CONNECT_TIMEOUT_SECONDS: float = float(os.getenv("MILVUS_CONNECT_TIMEOUT_SECONDS", "4"))
    MILVUS_SEARCH_TIMEOUT_SECONDS: float = float(os.getenv("MILVUS_SEARCH_TIMEOUT_SECONDS", "30"))
    MILVUS_COLLECTION_NAME: str = os.getenv("MILVUS_COLLECTION_NAME", "itsm_documents")
    
    # Embedding Configuration
    EMBEDDING_DIM: int = int(os.getenv("EMBEDDING_DIM", "384"))
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    
    # LLM Configuration
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-5-mini-2025-08-07")
    LLM_TEMPERATURE: float = float(os.getenv("LLM_TEMPERATURE", "0"))
    LLM_MAX_RETRIES: int = int(os.getenv("LLM_MAX_RETRIES", "2"))
    
    # Multimodal RAG Configuration
    MULTIMODAL_MODEL: str = os.getenv("MULTIMODAL_MODEL", "gpt-5-mini-2025-08-07")
    
    # Reranker Configuration
    RERANKER_MODEL: str = os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-12-v2")
    
    # File Processing Configuration
    CHUNK_SIZE: int = int(os.getenv("CHUNK_SIZE", "1000"))
    CHUNK_OVERLAP: int = int(os.getenv("CHUNK_OVERLAP", "200"))
    
    # Search Configuration
    SEARCH_TOP_K: int = int(os.getenv("SEARCH_TOP_K", "20"))
    RERANK_TOP_K: int = int(os.getenv("RERANK_TOP_K", "3"))
    
    # Chat History Configuration
    CHAT_HISTORY_DATABASE: str = os.getenv("CHAT_HISTORY_DATABASE", "agentic_itsm")
    CHAT_HISTORY_COLLECTION: str = os.getenv("CHAT_HISTORY_COLLECTION", "conversations")
    
    # LangSmith Configuration
    LANGSMITH_TRACING: bool = os.getenv("LANGSMITH_TRACING", "true").lower() == "true"
    LANGSMITH_API_KEY: Optional[str] = os.getenv("LANGSMITH_API_KEY")
    LANGSMITH_PROJECT: Optional[str] = os.getenv("LANGSMITH_PROJECT")
    
    # S3 Configuration
    PARENT_BUCKET_NAME: str = os.getenv("PARENT_BUCKET_NAME", "agentic-itsm-documents")

    # Graph Database Configuration
    NEO4J_URI: str = os.getenv("NEO4J_URI", "")
    NEO4J_USERNAME: str = os.getenv("NEO4J_USERNAME", "")
    NEO4J_PASSWORD: str = os.getenv("NEO4J_PASSWORD", "")
    NEO4J_DATABASE: str = os.getenv("NEO4J_DATABASE", "")

    #Confluence Configuration
    CONFLUENCE_URL: str = os.getenv("CONFLUENCE_URL", "")
    CONFLUENCE_USERNAME: str = os.getenv("CONFLUENCE_USERNAME", "")
    CONFLUENCE_API_TOKEN: str = os.getenv("CONFLUENCE_API_TOKEN", "")
    
    # Incident search: how often to copy incidents from ServiceNow. 0 = only at start-up.
    INCIDENT_REFRESH_MINUTES: float = float(os.getenv("INCIDENT_REFRESH_MINUTES", "60"))
    # The same log message creates at most one automatic incident in this period.
    INCIDENT_DEDUP_HOURS: float = float(os.getenv("INCIDENT_DEDUP_HOURS", "24"))

    # AWS Guardrail Configuration
    GUARDRAIL_IDENTIFIER: str = os.getenv("GUARDRAIL_IDENTIFIER") or "aig3f2568t21"
    GUARDRAIL_REGION: str = os.getenv("GUARDRAIL_REGION") or "ap-south-1"
    GUARDRAIL_VERSION: str = os.getenv("GUARDRAIL_VERSION") or "1"
    
    @classmethod
    def validate(cls) -> None:
        """Validate that all required environment variables are set."""
        required_vars = [
            "MONGO_DETAILS",
            "OPENAI_API_KEY",
            "DEEPGRAM_API_KEY",
            "NEO4J_URI",
            "NEO4J_USERNAME",
            "NEO4J_PASSWORD",
            "NEO4J_DATABASE"
        ]
        
        missing_vars = []
        for var in required_vars:
            if not getattr(cls, var):
                missing_vars.append(var)
        
        if missing_vars:
            raise ValueError(f"Missing required environment variables: {', '.join(missing_vars)}")


# Create global config instance
config = Config()
