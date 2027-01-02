from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Form
from typing import List
import time
from bson import ObjectId
import asyncio
import io
from datetime import datetime

from services.file_processing import process_uploaded_file
from services.embedding_service import store_embeddings
# get_gridfs_bucket is needed to write back to MongoDB
from utils.database import get_database, get_gridfs_bucket 
from utils.errors import log_with_reference
from utils.login import LoggedInUser, current_user
from logger import enhanced_logger, log_execution_time
from config import config
# from utils.s3_utils import upload_file_to_s3, check_bucket_exists

router = APIRouter()

def normalize_categories(values: List[str]) -> List[str]:
    """One category per file, sent as repeated form fields or as one comma-separated field."""
    names = [name.strip() for value in values for name in value.split(",") if name.strip()]
    # Searches look for "public" in lower case
    return ["public" if name.lower() == "public" else name for name in names]

def unreadable_pages_warning(pages: List[int], total: int) -> str:
    shown = ", ".join(str(page) for page in pages[:10])
    more = f" and {len(pages) - 10} more" if len(pages) > 10 else ""
    return f"Search cannot find the text on {len(pages)} of {total} pages, because they are pictures: {shown}{more}."

async def remove_failed_upload(bucket, grid_in: ObjectId, has_page_data: bool) -> None:
    """Otherwise the file is listed but never found, or found although its upload failed."""
    from services.milvus_service import delete_embeddings_by_file_id
    from services.page_content_service import delete_page_texts
    from services.page_metadata_service import delete_page_metadata
    steps = [(bucket.delete, grid_in)]
    if has_page_data:
        steps += [(delete, str(grid_in)) for delete in
                  (delete_page_texts, delete_page_metadata, delete_embeddings_by_file_id)]
    for delete, file_id in steps:
        try:
            await delete(file_id)
        except Exception as error:
            enhanced_logger.warning(f"Could not completely remove the failed upload {grid_in}: {error}")

@router.post("/upload")
@log_execution_time(logger_method='info')
async def upload_files(
    files: List[UploadFile] = File(...),
    categories: List[str] = Form(...),
    user: LoggedInUser = Depends(current_user)
):
    tenant_id = user.tenant_id
    responses = []
    db = get_database()
    loop = asyncio.get_running_loop()

    enhanced_logger.info(
        "File upload request received for dual storage (GridFS & S3)",
        extra_data={"file_count": len(files), "tenant_id": tenant_id, "email_id": user.email}
    )

    categories_list = normalize_categories(categories)
    if len(categories_list) == 1 and len(files) > 1:
        categories_list *= len(files)

    if len(files) != len(categories_list):
        raise HTTPException(
            status_code=400,
            detail=f"Mismatched number of files ({len(files)}) and categories ({len(categories_list)})"
        )
    
    # bucket_exists = await loop.run_in_executor(None, check_bucket_exists, config.PARENT_BUCKET_NAME)
    # if not bucket_exists:
    #     enhanced_logger.error(f"S3 bucket '{config.PARENT_BUCKET_NAME}' not found.")
    #     raise HTTPException(status_code=500, detail=f"S3 bucket '{config.PARENT_BUCKET_NAME}' not found")

    for i, file in enumerate(files):
        start_time = time.time()
        grid_in = None
        storing = False  # True once texts or search entries of this file may be in a database
        category = categories_list[i]
        # s3_key = f"{tenant_id}/{category}/{file.filename}"

        try:
            # 1. Read the file into memory ONCE.
            contents = await file.read()

            # 2. Get GridFS bucket
            bucket = get_gridfs_bucket()

            # 3. Upload to GridFS first to get a stable file_id. This also creates the initial document in `docs.files`.
            grid_in = await bucket.upload_from_stream(
                file.filename,
                io.BytesIO(contents),
                metadata={"contentType": file.content_type, "tenant_id": tenant_id}
            )
            file_id = str(grid_in)
            enhanced_logger.info(f"File uploaded to GridFS with file_id: {file_id}", extra_data={"filename": file.filename})

            # 4. Upload the same content to S3.
            # await loop.run_in_executor(None, upload_file_to_s3, io.BytesIO(contents), config.PARENT_BUCKET_NAME, s3_key)
            
            # 5. Update the document GridFS created with our additional metadata (S3 info, category, etc.).
            file_metadata_update = {
                "tenant_id": tenant_id,
                "email_id": user.email,
                "category": category,
                "s3_key": "Temp disabled",
                "s3_bucket": config.PARENT_BUCKET_NAME,
                "file_name": file.filename,
                "created_at": datetime.utcnow()
            }
            await db["docs.files"].update_one(
                {"_id": ObjectId(file_id)},
                {"$set": file_metadata_update}
            )

            # 6. Process file for chunking from in-memory bytes.
            # Exclude structured data files from multimodal processing
            is_structured_data = file.content_type in [
                "text/csv",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ]
            use_multimodal = file.content_type == "application/pdf" and not is_structured_data
            
            processed_data = await process_uploaded_file(
                contents, file.content_type, file.filename, 
                file_id=file_id, use_multimodal=use_multimodal
            )
            
            storing = True
            # Handle multimodal PDF data structure
            if isinstance(processed_data, dict) and "chunks" in processed_data:
                # Multimodal PDF processing
                multimodal_data = processed_data
                text_chunks_raw = multimodal_data["chunks"]
                # Extract text from chunks for encoding
                text_chunks_for_encoding = [
                    chunk.text if hasattr(chunk, 'text') else str(chunk) 
                    for chunk in text_chunks_raw
                ]
                
                # Store page-level metadata in MongoDB
                from services.page_metadata_service import store_multiple_page_metadata
                page_image_descriptions = multimodal_data.get("page_image_descriptions", {})
                page_images = multimodal_data.get("page_images", {})
                hyperlinks = multimodal_data.get("hyperlinks", {})
                
                # Prepare page metadata for bulk storage
                page_metadata_dict = {}
                all_page_nums = set(
                    list(page_image_descriptions.keys()) + 
                    list(page_images.keys()) + 
                    list(hyperlinks.keys())
                )
                
                for page_num in all_page_nums:
                    page_metadata_dict[page_num] = {
                        "image_descriptions": page_image_descriptions.get(page_num, []),
                        "page_images_base64": page_images.get(page_num, []),
                        "hyperlinks": hyperlinks.get(page_num, [])
                    }
                
                if page_metadata_dict:
                    await store_multiple_page_metadata(file_id, page_metadata_dict)
                    enhanced_logger.info(f"Stored page metadata for {len(page_metadata_dict)} pages")
                
                # Store pre-extracted page texts for fast tool retrieval
                page_texts = multimodal_data.get("page_texts", {})
                if page_texts:
                    from services.page_content_service import store_page_texts
                    await store_page_texts(file_id, page_texts)
                    enhanced_logger.info(f"Stored page texts for {len(page_texts)} pages")
                
            else:
                # Simple text chunks (list of strings)
                text_chunks_raw = processed_data
                text_chunks_for_encoding = processed_data
                multimodal_data = None
            
            # 7. Generate and store embeddings in Milvus.
            from services.embedding_service import get_retrieval_model
            retrieval_model = get_retrieval_model()
            chunk_embeddings = await asyncio.to_thread(
                retrieval_model.encode, text_chunks_for_encoding, convert_to_tensor=True
            )
            
            if chunk_embeddings is not None and len(chunk_embeddings) > 0:
                await store_embeddings(
                    file_id=file_id, 
                    filename=file.filename, 
                    chunks=text_chunks_raw,  # Pass enriched chunks if multimodal
                    embeddings=chunk_embeddings, 
                    tenant_id=tenant_id, 
                    category=category,
                    multimodal_data=multimodal_data  # Pass multimodal metadata
                )
                
            processing_time = time.time() - start_time
            
            num_chunks = len(text_chunks_raw) if isinstance(text_chunks_raw, list) else len(text_chunks_raw.get("chunks", [])) if isinstance(text_chunks_raw, dict) else 0
            
            responses.append({
                "filename": file.filename, "file_id": file_id, "category": category,
                "num_chunks": num_chunks, "message": "Success"
            })
            if multimodal_data and multimodal_data["unreadable_pages"]:
                responses[-1]["warning"] = unreadable_pages_warning(
                    multimodal_data["unreadable_pages"], multimodal_data["total_pages"])
            
            enhanced_logger.info("File processed and stored in GridFS & S3 successfully", extra_data=responses[-1])
            
        except Exception as e:
            enhanced_logger.exception("File upload and processing failed", exc_info=e, extra_data={"filename": file.filename})
            if grid_in is not None:
                await remove_failed_upload(bucket, grid_in, storing)
            responses.append({"filename": file.filename, "error": log_with_reference(f"Upload of {file.filename}", e), "message": "Upload failed"})

    return {"results": responses}