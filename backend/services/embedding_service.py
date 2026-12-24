import datetime
import json
from typing import List, Union, Any, Optional, Dict
from bson import ObjectId
import torch

from utils.database import get_database
from logger import enhanced_logger, log_execution_time
from config import config

# Global retrieval model
retrieval_model = None

@log_execution_time(logger_method='info')
def get_retrieval_model():
    """Get the SentenceTransformer model instance."""
    global retrieval_model
    if retrieval_model is None:
        enhanced_logger.info("Initializing SentenceTransformer model...")
        from sentence_transformers import SentenceTransformer
        retrieval_model = SentenceTransformer(config.EMBEDDING_MODEL)
        enhanced_logger.info("SentenceTransformer model initialized.")
    return retrieval_model

@log_execution_time(logger_method='info')
async def store_embeddings(
    file_id: str, 
    filename: str, 
    chunks: Union[List[str], List[Any]], 
    embeddings: torch.Tensor, 
    tenant_id: str, 
    category: str,
    multimodal_data: Optional[Dict[str, Any]] = None
):
    """
    Store embeddings in Milvus with optional multimodal metadata.
    
    Args:
        file_id: MongoDB file_id
        filename: Original filename
        chunks: List of chunks (strings or objects with .text and .metadata)
        embeddings: Tensor of embeddings
        tenant_id: Tenant identifier
        category: File category
        multimodal_data: Optional multimodal metadata (page_images, hyperlinks, etc.)
    """
    enhanced_logger.info(f"Storing {len(chunks)} embeddings for file_id: {file_id}")
    try:
        # Import here to avoid circular imports
        from services.milvus_service import insert_embeddings
        
        # Prepare data for Milvus insertion
        embeddings_data = []
        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            # Extract text and metadata from chunk
            if isinstance(chunk, str):
                chunk_text = chunk
                page_number = None
                section_path = None
                linked_page_ids = []
                pdf_id = None
                covered_pages = []
            else:
                # Chunk is an object with .text and .metadata
                chunk_text = chunk.text if hasattr(chunk, 'text') else str(chunk)
                metadata = getattr(chunk, 'metadata', None)
                if metadata:
                    page_number = getattr(metadata, 'page_number', None)
                    section_path = getattr(metadata, 'section_path', None)
                    linked_page_ids = getattr(metadata, 'linked_page_ids', [])
                    pdf_id = getattr(metadata, 'pdf_id', None)
                    covered_pages = getattr(metadata, 'covered_pages', [])
                else:
                    page_number = None
                    section_path = None
                    linked_page_ids = []
                    pdf_id = None
                    covered_pages = []
            
            # Prepare embedding data with metadata
            embedding_data = {
                "file_id": file_id,
                "filename": filename,  
                "chunk_index": i,
                "text": chunk_text,
                "embedding": embedding.tolist(),
                "tenant_id": tenant_id, 
                "category": category,    
                "mongo_id": f"{file_id}_{i}"
            }
            
            # Add multimodal metadata if available
            if page_number is not None:
                embedding_data["page_number"] = page_number
            if section_path:
                embedding_data["section_path"] = section_path
            if linked_page_ids:
                embedding_data["linked_page_ids"] = json.dumps(linked_page_ids)
            if pdf_id:
                embedding_data["pdf_id"] = pdf_id
            if covered_pages:
                embedding_data["covered_pages"] = json.dumps(covered_pages)
            
            embeddings_data.append(embedding_data)
        
        # Insert into Milvus
        await insert_embeddings(embeddings_data)
        
        enhanced_logger.info(
            "Embeddings stored successfully in Milvus",
            extra_data={
                "file_id": file_id,
                "chunks_count": len(chunks),
                "embeddings_count": len(embeddings),
                "has_multimodal_metadata": multimodal_data is not None
            }
        )
    except Exception as e:
        enhanced_logger.exception(f"Failed to store embeddings for file_id: {file_id}", exc_info=e)
        raise