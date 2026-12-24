import os
from typing import List, Dict
from sentence_transformers import CrossEncoder
from logger import enhanced_logger, log_execution_time
from config import config

# Global reranker instance
reranker_instance = None

@log_execution_time(logger_method='info')
def get_reranker():
    """Get the CrossEncoder reranker instance."""
    global reranker_instance
    if reranker_instance is None:
        enhanced_logger.info("Initializing CrossEncoder reranker model...")
        try:
            # Using ms-marco-MiniLM-L-12-v2 model as requested
            reranker_instance = CrossEncoder(config.RERANKER_MODEL)
            enhanced_logger.info("CrossEncoder reranker model initialized.")
        except Exception as e:
            enhanced_logger.exception("Failed to initialize CrossEncoder reranker model.", exc_info=e)
            raise
    return reranker_instance

@log_execution_time(logger_method='info')
async def rerank_documents(question: str, documents: List[Dict], top_k: int = 3) -> List[Dict]:
    """
    Rerank retrieved documents using the CrossEncoder model.
    
    This is now async - the CPU-bound predict() call is offloaded to a thread pool
    to avoid blocking the event loop during inference.
    
    Args:
        question: The user's question
        documents: List of document dictionaries with 'text' field
        top_k: Number of top documents to return after reranking
        
    Returns:
        List of reranked documents
    """
    import asyncio
    
    enhanced_logger.info(f"Reranking {len(documents)} documents for question: '{question}'")
    
    if not documents:
        enhanced_logger.debug("No documents to rerank.")
        return []
    
    try:
        reranker = get_reranker()
        
        # Prepare pairs for reranking: (question, document_text)
        pairs = [(question, doc['text']) for doc in documents]
        
        # Offload blocking inference to thread pool to avoid blocking event loop
        scores = await asyncio.to_thread(reranker.predict, pairs)
        
        # Combine documents with their scores
        scored_docs = []
        for i, (doc, score) in enumerate(zip(documents, scores)):
            scored_docs.append({
                **doc,
                'rerank_score': float(score),
                'rerank_rank': i + 1
            })
        
        # Sort by score (descending)
        scored_docs.sort(key=lambda x: x['rerank_score'], reverse=True)
        
        # Take top_k documents
        reranked_docs = scored_docs[:top_k]
        
        enhanced_logger.info(
            f"Reranking completed. Top document score: {reranked_docs[0]['rerank_score'] if reranked_docs else 0}"
        )
        
        return reranked_docs
        
    except Exception as e:
        enhanced_logger.exception("Failed to rerank documents.", exc_info=e)
        # Return original documents if reranking fails
        return documents[:top_k]
