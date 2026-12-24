from fastapi import APIRouter, HTTPException
from bson import ObjectId

from utils.database import get_database, get_gridfs_bucket
from services.milvus_service import get_milvus_manager, get_milvus_entity_count,clear_milvus_collection
from logger import enhanced_logger, log_execution_time
from config import config

router = APIRouter()

@log_execution_time(logger_method='info')
@router.delete("/knowledge-base/clear")
async def clear_knowledge_base():
    """Clear all documents and embeddings from the knowledge base."""
    enhanced_logger.info("Request received to clear the knowledge base.")
    try:
        database = get_database()
        bucket = get_gridfs_bucket()
        
        embeddings_deleted_from_milvus = await get_milvus_entity_count()
        
        files_deleted = 0
        cursor = database["docs.files"].find()
        async for file_doc in cursor:
            await bucket.delete(file_doc["_id"])
            files_deleted += 1
        
        # Clear additional multimodal PDF collections
        page_metadata_deleted = await database["docs.page_metadata"].delete_many({})
        page_texts_deleted = await database["docs.page_texts"].delete_many({})
        enhanced_logger.info(
            f"Cleared multimodal collections: {page_metadata_deleted.deleted_count} page_metadata, "
            f"{page_texts_deleted.deleted_count} page_texts"
        )
        
        # Correctly clear the Milvus collection
        await clear_milvus_collection()
        
        enhanced_logger.info(
            "Knowledge base cleared successfully",
            extra_data={
                "embeddings_deleted_from_milvus": embeddings_deleted_from_milvus,
                "files_deleted": files_deleted
            }
        )
        
        return {
            "message": "Knowledge base cleared successfully",
            "embeddings_deleted_from_milvus": embeddings_deleted_from_milvus,
            "files_deleted": files_deleted
        }
    except Exception as e:
        enhanced_logger.exception(
            "Failed to clear knowledge base",
            exc_info=e
        )
        raise HTTPException(status_code=500, detail=f"Failed to clear knowledge base: {str(e)}")

@log_execution_time(logger_method='info')
@router.get("/knowledge-base/stats")
async def get_knowledge_base_stats():
    """Get statistics about the current knowledge base."""
    enhanced_logger.info("Request received for knowledge base statistics.")
    try:
        database = get_database()
        
        embeddings_count = await get_milvus_entity_count()
        files_count = await database["docs.files"].count_documents({})
        
        # Get Milvus info through the MilvusManager
        milvus_manager = await get_milvus_manager()
        
        milvus_stats = {
            "total_embeddings": embeddings_count,
            "total_files": files_count,
            "milvus_collection": config.MILVUS_COLLECTION_NAME,
            "embedding_dimension": config.EMBEDDING_DIM,  
            "cache_status": "active" if milvus_manager.is_milvus_ready() else "empty"
        }
        
        enhanced_logger.info("Successfully retrieved knowledge base stats.", extra_data=milvus_stats)
        return milvus_stats
    except Exception as e:
        enhanced_logger.exception("An error occurred while fetching knowledge base stats.", exc_info=e)
        raise HTTPException(status_code=500, detail=f"Failed to get stats: {str(e)}")
