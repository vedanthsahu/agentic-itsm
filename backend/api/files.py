from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from bson import ObjectId

from utils.database import get_database, get_gridfs_bucket
from services.milvus_service import delete_embeddings_by_file_id, load_embeddings_to_milvus
from logger import enhanced_logger, log_execution_time

router = APIRouter()

@router.get("/files")
@log_execution_time(logger_method='info')
async def list_files():
    """List all uploaded files in the knowledge base."""
    enhanced_logger.info("Request received to list all files.")
    try:
        database = get_database()
        files = []
        cursor = database["docs.files"].find()
        count = 0
        async for doc in cursor:
            count += 1
            files.append({
                "fileId": str(doc["_id"]),
                "fileName": doc.get("file_name"),
                "createdTime": doc.get("created_at"),
                "category": doc.get("category")
            })
        
        enhanced_logger.info(
            "List files request completed",
            extra_data={"total_files_found": count}
        )
        
        return files
    except Exception as e:
        enhanced_logger.exception("An error occurred while listing files.", exc_info=e)
        raise HTTPException(status_code=500, detail="An internal error occurred while listing files.")

@router.get("/files/download/{file_id}")
@log_execution_time(logger_method='info')
async def download_file(file_id: str):
    """Download a specific file by its ID."""
    enhanced_logger.info(f"Request received to download file with ID: {file_id}")
    try:
        if not ObjectId.is_valid(file_id):
            enhanced_logger.warning(f"Invalid file ID format: {file_id}")
            raise HTTPException(status_code=400, detail="Invalid file ID")
        
        database = get_database()
        bucket = get_gridfs_bucket()
        
        file_doc = await database["docs.files"].find_one({"_id": ObjectId(file_id)})
        
        if file_doc is None:
            enhanced_logger.warning(f"File with ID not found: {file_id}")
            raise HTTPException(status_code=404, detail="File not found")
        
        grid_out = await bucket.open_download_stream(ObjectId(file_id))
        
        enhanced_logger.info(f"Successfully streaming file: {file_doc['filename']} (ID: {file_id})")
        return StreamingResponse(
            grid_out,
            media_type=file_doc.get("contentType", "application/octet-stream"),
            headers={
                "Content-Disposition": f"attachment; filename={file_doc['filename']}"
            })
    except HTTPException:
        raise
    except Exception as e:
        enhanced_logger.exception(f"An error occurred while downloading file with ID: {file_id}", exc_info=e)
        raise HTTPException(status_code=500, detail="An internal error occurred while downloading the file.")

@router.delete("/files/{file_id}")
@log_execution_time(logger_method='info')
async def delete_file(file_id: str):
    """Delete a specific file and its associated embeddings from the knowledge base."""
    enhanced_logger.info(f"Request received to delete file with ID: {file_id}")
    try:
        if not ObjectId.is_valid(file_id):
            enhanced_logger.warning(f"Invalid file ID format: {file_id}")
            raise HTTPException(status_code=400, detail="Invalid file ID")
        
        database = get_database()
        bucket = get_gridfs_bucket()
        
        # Check if file exists
        file_doc = await database["docs.files"].find_one({"_id": ObjectId(file_id)})
        if file_doc is None:
            enhanced_logger.warning(f"File with ID not found: {file_id}")
            raise HTTPException(status_code=404, detail="File not found")
        
        filename = file_doc.get("file_name", "unknown")
        
        # Delete embeddings from Milvus and get the correct count
        embeddings_deleted_count = await delete_embeddings_by_file_id(file_id)
        enhanced_logger.info(
            f"Deleted {embeddings_deleted_count} embeddings from Milvus for file: {filename}",
            extra_data={"file_id": file_id}
        )
        
        # Delete the file from GridFS
        await bucket.delete(ObjectId(file_id))
        enhanced_logger.info(f"Deleted file from GridFS: {filename} (ID: {file_id})")
                
        enhanced_logger.info(
            "File deletion completed successfully",
            extra_data={
                "file_id": file_id,
                "filename": filename,
                "embeddings_deleted": embeddings_deleted_count
            }
        )
        
        return {
            "message": f"File '{filename}' deleted successfully",
            "file_id": file_id,
            "embeddings_deleted": embeddings_deleted_count
        }
    except HTTPException:
        raise
    except Exception as e:
        enhanced_logger.exception(
            f"An error occurred while deleting file with ID: {file_id}",
            exc_info=e,
            extra_data={"file_id": file_id}
        )
        raise HTTPException(status_code=500, detail="An internal error occurred while deleting the file.")
