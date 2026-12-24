# -*- coding: utf-8 -*-
"""
Page Metadata Service
Stores and retrieves page-level multimodal metadata (image descriptions, images, hyperlinks).
This complements chunk-level metadata stored in Milvus.
"""

from typing import Dict, List, Optional
from datetime import datetime
from bson import ObjectId
from pymongo.operations import UpdateOne

from utils.database import get_database
from logger import enhanced_logger


async def store_page_metadata(
    file_id: str,
    page_number: int,
    image_descriptions: Optional[List[str]] = None,
    page_images_base64: Optional[List[str]] = None,
    hyperlinks: Optional[List[int]] = None
) -> None:
    """
    Store page-level metadata in MongoDB.
    
    Args:
        file_id: The GridFS file_id of the PDF
        page_number: Page number (1-indexed)
        image_descriptions: List of LLM-generated descriptions for images on this page
        page_images_base64: List of base64-encoded images from this page (optional, for reference)
        hyperlinks: List of destination page numbers linked from this page
    """
    db = get_database()
    collection = db["docs.page_metadata"]
    
    try:
        await collection.update_one(
            {"file_id": file_id, "page_number": page_number},
            {
                "$set": {
                    "image_descriptions": image_descriptions or [],
                    "page_images_base64": page_images_base64 or [],  # Store for potential future use
                    "hyperlinks": hyperlinks or [],
                    "updated_at": datetime.utcnow()
                },
                "$setOnInsert": {
                    "created_at": datetime.utcnow()
                }
            },
            upsert=True
        )
        enhanced_logger.debug(
            f"Stored page metadata for file_id={file_id}, page={page_number}, "
            f"images={len(image_descriptions) if image_descriptions else 0}, "
            f"hyperlinks={len(hyperlinks) if hyperlinks else 0}"
        )
    except Exception as e:
        enhanced_logger.exception(
            f"Failed to store page metadata for file_id={file_id}, page={page_number}",
            exc_info=e
        )
        raise


async def store_multiple_page_metadata(
    file_id: str,
    page_metadata: Dict[int, Dict]
) -> None:
    """
    Store metadata for multiple pages in bulk.
    
    Args:
        file_id: The GridFS file_id of the PDF
        page_metadata: Dict mapping page_number to metadata dict:
            {
                page_number: {
                    "image_descriptions": List[str],
                    "page_images_base64": List[str],
                    "hyperlinks": List[int]
                }
            }
    """
    db = get_database()
    collection = db["docs.page_metadata"]
    
    operations = []
    for page_num, metadata in page_metadata.items():
        operations.append(
            UpdateOne(
                {"file_id": file_id, "page_number": page_num},
                {
                    "$set": {
                        "image_descriptions": metadata.get("image_descriptions", []),
                        "page_images_base64": metadata.get("page_images_base64", []),
                        "hyperlinks": metadata.get("hyperlinks", []),
                        "updated_at": datetime.utcnow()
                    },
                    "$setOnInsert": {
                        "created_at": datetime.utcnow()
                    }
                },
                upsert=True
            )
        )
    
    if operations:
        try:
            await collection.bulk_write(operations)
            enhanced_logger.info(
                f"Stored metadata for {len(operations)} pages for file_id: {file_id}"
            )
        except Exception as e:
            enhanced_logger.exception(
                f"Failed to bulk store page metadata for file_id: {file_id}",
                exc_info=e
            )
            raise


async def get_page_metadata(
    file_id: str,
    page_number: int
) -> Optional[Dict]:
    """
    Retrieve metadata for a specific page.
    
    Args:
        file_id: The GridFS file_id of the PDF
        page_number: Page number (1-indexed)
        
    Returns:
        Dict with keys: image_descriptions, page_images_base64, hyperlinks, or None if not found
    """
    db = get_database()
    collection = db["docs.page_metadata"]
    
    try:
        doc = await collection.find_one(
            {"file_id": file_id, "page_number": page_number},
            {"_id": 0, "image_descriptions": 1, "page_images_base64": 1, "hyperlinks": 1}
        )
        return doc
    except Exception as e:
        enhanced_logger.exception(
            f"Failed to retrieve page metadata for file_id={file_id}, page={page_number}",
            exc_info=e
        )
        return None


async def get_pages_metadata(
    file_id: str,
    page_numbers: List[int]
) -> Dict[int, Dict]:
    """
    Retrieve metadata for multiple pages at once.
    
    Args:
        file_id: The GridFS file_id of the PDF
        page_numbers: List of page numbers (1-indexed)
        
    Returns:
        Dict mapping page_number to metadata dict
    """
    db = get_database()
    collection = db["docs.page_metadata"]
    
    try:
        cursor = collection.find(
            {"file_id": file_id, "page_number": {"$in": page_numbers}},
            {"_id": 0, "page_number": 1, "image_descriptions": 1, "page_images_base64": 1, "hyperlinks": 1}
        )
        
        result = {}
        async for doc in cursor:
            page_num = doc.pop("page_number")
            result[page_num] = doc
        
        return result
    except Exception as e:
        enhanced_logger.exception(
            f"Failed to retrieve pages metadata for file_id={file_id}, pages={page_numbers}",
            exc_info=e
        )
        return {}


async def delete_page_metadata(file_id: str) -> None:
    """
    Delete all page metadata for a file (e.g., when file is deleted).
    
    Args:
        file_id: The GridFS file_id of the PDF
    """
    db = get_database()
    collection = db["docs.page_metadata"]
    
    try:
        result = await collection.delete_many({"file_id": file_id})
        enhanced_logger.info(f"Deleted {result.deleted_count} page metadata entries for file_id: {file_id}")
    except Exception as e:
        enhanced_logger.exception(
            f"Failed to delete page metadata for file_id: {file_id}",
            exc_info=e
        )
        raise

