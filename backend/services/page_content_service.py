# -*- coding: utf-8 -*-
"""
Page Content Service
Extracts specific pages from PDFs stored in GridFS for agentic navigation.
"""

import io
from typing import Dict, List, Optional
from bson import ObjectId
import fitz  # PyMuPDF
from utils.database import get_gridfs_bucket
from logger import enhanced_logger
from config import config


async def extract_page_from_gridfs(
    file_id: str, 
    page_number: int, 
    extra_pages: int = 2
) -> str:
    """
    Extract page content from a PDF stored in GridFS.
    
    Args:
        file_id: MongoDB ObjectId of the file in GridFS
        page_number: Page number to extract (1-indexed)
        extra_pages: Number of additional pages to include after the target page
        
    Returns:
        Combined text content from target page + extra pages
    """
    try:
        bucket = get_gridfs_bucket()
        
        # Download PDF from GridFS
        grid_out = await bucket.open_download_stream(ObjectId(file_id))
        pdf_bytes = await grid_out.read()
        grid_out.close()
        
        # Open PDF with PyMuPDF
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        total_pages = len(doc)
        
        if page_number < 1 or page_number > total_pages:
            doc.close()
            return f"Error: Page {page_number} is out of range. Document has {total_pages} pages."
        
        # Extract content from target page + extra pages
        content_parts = []
        end_page = min(page_number + extra_pages, total_pages)
        
        for page_num in range(page_number, end_page + 1):
            page = doc[page_num - 1]  # Convert to 0-indexed
            text = page.get_text("text")
            content_parts.append(f"\n=== Page {page_num} ===\n")
            content_parts.append(text)
        
        doc.close()
        
        result = "".join(content_parts)
        enhanced_logger.info(f"Extracted pages {page_number}-{end_page} from file_id: {file_id}")
        return result
        
    except Exception as e:
        enhanced_logger.exception(f"Failed to extract page {page_number} from file_id {file_id}", exc_info=e)
        return f"Error: Failed to extract page content: {str(e)}"


async def get_filename_from_file_id(file_id: str) -> Optional[str]:
    """
    Get the filename for a file_id to use as document identifier for tools.
    
    Args:
        file_id: MongoDB ObjectId of the file
    
    Returns:
        Filename (without extension) or None if not found
    """
    try:
        from utils.database import get_database
        
        db = get_database()
        file_doc = await db["docs.files"].find_one({"_id": ObjectId(file_id)})
        
        if file_doc:
            filename = file_doc.get("filename") or file_doc.get("file_name", "")
            if filename:
                # Return filename without extension
                from pathlib import Path
                return Path(filename).stem
        
        return None
    except Exception as e:
        enhanced_logger.warning(f"Failed to get filename for file_id {file_id}: {e}")
        return None


def _extract_page_from_gridfs_sync(file_id: str, page_number: int, extra_pages: int = 2) -> str:
    """
    Synchronous version of extract_page_from_gridfs for use in threads.
    Uses PyMongo (sync) instead of Motor (async) to avoid event loop conflicts.
    
    Args:
        file_id: MongoDB ObjectId of the file in GridFS
        page_number: Page number to extract (1-indexed)
        extra_pages: Number of additional pages to include after the target page
        
    Returns:
        Combined text content from target page + extra pages
    """
    try:
        from pymongo import MongoClient
        import gridfs
        
        # Create a new sync MongoDB client for this thread
        sync_client = MongoClient(config.MONGO_DETAILS)
        sync_db = sync_client[config.DB_NAME]
        fs = gridfs.GridFS(sync_db, collection="docs")
        
        # Download PDF from GridFS (sync)
        grid_out = fs.get(ObjectId(file_id))
        pdf_bytes = grid_out.read()
        grid_out.close()
        
        # Open PDF with PyMuPDF
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        total_pages = len(doc)
        
        if page_number < 1 or page_number > total_pages:
            doc.close()
            sync_client.close()
            return f"Error: Page {page_number} is out of range. Document has {total_pages} pages."
        
        # Extract content from target page + extra pages
        content_parts = []
        end_page = min(page_number + extra_pages, total_pages)
        
        for page_num in range(page_number, end_page + 1):
            page = doc[page_num - 1]  # Convert to 0-indexed
            text = page.get_text("text")
            content_parts.append(f"\n=== Page {page_num} ===\n")
            content_parts.append(text)
        
        doc.close()
        sync_client.close()
        
        result = "".join(content_parts)
        enhanced_logger.info(f"Extracted pages {page_number}-{end_page} from file_id: {file_id}")
        return result
        
    except Exception as e:
        enhanced_logger.exception(f"Failed to extract page {page_number} from file_id {file_id}", exc_info=e)
        return f"Error: Failed to extract page content: {str(e)}"


def _get_filename_from_file_id_sync(file_id: str) -> Optional[str]:
    """
    Synchronous version of get_filename_from_file_id for use in threads.
    Uses PyMongo (sync) instead of Motor (async).
    
    Args:
        file_id: MongoDB ObjectId of the file
        
    Returns:
        Filename (without extension) or None if not found
    """
    try:
        from pymongo import MongoClient
        
        # Create a new sync MongoDB client for this thread
        sync_client = MongoClient(config.MONGO_DETAILS)
        sync_db = sync_client[config.DB_NAME]
        
        file_doc = sync_db["docs.files"].find_one({"_id": ObjectId(file_id)})
        sync_client.close()
        
        if file_doc:
            filename = file_doc.get("filename") or file_doc.get("file_name", "")
            if filename:
                from pathlib import Path
                return Path(filename).stem
        
        return None
    except Exception as e:
        enhanced_logger.warning(f"Failed to get filename for file_id {file_id}: {e}")
        return None


def _get_page_texts_from_db_sync(file_id: str, page_numbers: List[int]) -> Dict[int, str]:
    """
    Retrieve pre-extracted page texts from MongoDB (fast path).
    
    Args:
        file_id: MongoDB ObjectId of the file
        page_numbers: List of page numbers to retrieve (1-indexed)
        
    Returns:
        Dict mapping page_number -> text_content, or empty dict if not found
    """
    try:
        from pymongo import MongoClient
        
        sync_client = MongoClient(config.MONGO_DETAILS)
        sync_db = sync_client[config.DB_NAME]
        collection = sync_db["docs.page_texts"]
        
        cursor = collection.find(
            {"file_id": file_id, "page_number": {"$in": page_numbers}},
            {"_id": 0, "page_number": 1, "text_content": 1}
        )
        
        result = {}
        for doc in cursor:
            result[doc["page_number"]] = doc["text_content"]
        
        sync_client.close()
        
        if result:
            enhanced_logger.debug(f"Retrieved {len(result)} page texts from MongoDB for file_id: {file_id}")
        
        return result
        
    except Exception as e:
        enhanced_logger.warning(f"Failed to get page texts from MongoDB for file_id {file_id}: {e}")
        return {}


def _extract_pages_from_gridfs_sync(file_id: str, page_numbers: List[int]) -> str:
    """
    Extract multiple pages from a PDF stored in GridFS (batch version, fallback).
    Uses PyMongo (sync) instead of Motor (async) to avoid event loop conflicts.
    
    Args:
        file_id: MongoDB ObjectId of the file in GridFS
        page_numbers: List of page numbers to extract (1-indexed)
        
    Returns:
        Combined text content from all specified pages
    """
    try:
        from pymongo import MongoClient
        import gridfs
        
        sync_client = MongoClient(config.MONGO_DETAILS)
        sync_db = sync_client[config.DB_NAME]
        fs = gridfs.GridFS(sync_db, collection="docs")
        
        grid_out = fs.get(ObjectId(file_id))
        pdf_bytes = grid_out.read()
        grid_out.close()
        
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        total_pages = len(doc)
        
        content_parts = []
        
        for page_num in sorted(page_numbers):
            if page_num < 1 or page_num > total_pages:
                content_parts.append(f"\n=== Page {page_num} ===\n")
                content_parts.append(f"[Page {page_num} is out of range. Document has {total_pages} pages.]\n")
                continue
            
            page = doc[page_num - 1]
            text = page.get_text("text")
            content_parts.append(f"\n=== Page {page_num} ===\n")
            content_parts.append(text)
        
        doc.close()
        sync_client.close()
        
        result = "".join(content_parts)
        enhanced_logger.info(
            f"Extracted {len(page_numbers)} pages from GridFS for file_id: {file_id}",
            extra_data={"page_numbers": sorted(page_numbers)}
        )
        return result
        
    except Exception as e:
        enhanced_logger.exception(f"Failed to extract pages {page_numbers} from file_id {file_id}", exc_info=e)
        return f"Error: Failed to extract page content: {str(e)}"


async def delete_page_texts(file_id: str) -> None:
    """Delete the page texts of a file."""
    from utils.database import get_database
    await get_database()["docs.page_texts"].delete_many({"file_id": file_id})


async def store_page_texts(file_id: str, page_texts: Dict[int, str]) -> None:
    """
    Store pre-extracted page texts in MongoDB for fast retrieval.
    
    Args:
        file_id: MongoDB ObjectId of the file
        page_texts: Dict mapping page_number -> text_content
    """
    from utils.database import get_database
    from datetime import datetime
    from pymongo.operations import InsertOne
    
    db = get_database()
    collection = db["docs.page_texts"]
    
    try:
        operations = []
        for page_num, text_content in page_texts.items():
            operations.append(
                InsertOne({
                    "file_id": file_id,
                    "page_number": page_num,
                    "text_content": text_content,
                    "created_at": datetime.utcnow()
                })
            )
        
        if operations:
            await collection.delete_many({"file_id": file_id})
            await collection.bulk_write(operations)
            enhanced_logger.info(f"Stored {len(operations)} page texts for file_id: {file_id}")
            
    except Exception as e:
        enhanced_logger.exception(f"Failed to store page texts for file_id: {file_id}", exc_info=e)
        raise
