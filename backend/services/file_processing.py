from fastapi import UploadFile, HTTPException
from typing import Iterable, List, Union, Any, Dict
from logger import enhanced_logger, log_execution_time
from utils.pdf_reader import extract_text_from_pdf
from utils.doc_reader import extract_text_from_docx
from utils.txt_reader import extract_text_from_txt
from utils.text_chunker import chunk_text_by_newlines
from utils.errors import NoTextFound
import io
import traceback

def _require_text(texts: Iterable[str]) -> None:
    if not any(text.strip() for text in texts):
        raise NoTextFound("No text was found in this file.")

@log_execution_time(logger_method='info')
async def process_uploaded_file(
    file_bytes: bytes, 
    content_type: str, 
    filename: str,
    file_id: str = None,
    use_multimodal: bool = True
) -> Union[List[str], Dict[str, Any]]:
    """
    Process an uploaded file's bytes (PDF, DOCX, TXT, XLSX, CSV) and return text chunks.
    For PDFs with use_multimodal=True, returns enriched multimodal data.
    This function is independent of the FastAPI UploadFile object.

    Args:
        file_bytes: File content as bytes
        content_type: MIME type of the file
        filename: Original filename
        file_id: MongoDB file_id (required for multimodal PDF processing)
        use_multimodal: Whether to use multimodal processing for PDFs (default: True)

    Returns:
        For PDFs with multimodal: Dict with chunks, tables, metadata
        For other files: List of text chunks (strings)
        
    Raises:
        HTTPException 400 if the file type is not supported or the file has no text.
    """
    enhanced_logger.info(f"Processing uploaded file: {filename} ({content_type})")
    try:
        # Route based on MIME type
        if content_type == "application/pdf":
            # Use multimodal processing for PDFs (icons, hyperlinks, images)
            if use_multimodal and file_id:
                from services.multimodal_pdf.processor import process_multimodal_pdf
                multimodal_data = await process_multimodal_pdf(file_bytes, filename, file_id)
                _require_text(chunk.text for chunk in multimodal_data["chunks"])
                return multimodal_data
            else:
                # Fallback to simple text extraction
                text = extract_text_from_pdf(io.BytesIO(file_bytes))
                chunks = chunk_text_by_newlines(text)

        elif content_type in ["application/vnd.openxmlformats-officedocument.wordprocessingml.document"]:
            text = extract_text_from_docx(file_bytes)
            chunks = chunk_text_by_newlines(text)

        elif content_type == "text/plain":
            text = extract_text_from_txt(file_bytes)
            chunks = chunk_text_by_newlines(text)

        elif content_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
            from utils.excel_reader import extract_text_from_excel
            chunks = extract_text_from_excel(file_bytes, filename)

        elif content_type == "text/csv":
            from utils.csv_reader import extract_text_from_csv
            chunks = extract_text_from_csv(file_bytes, filename)

        elif content_type == "application/msword":  # old .doc
            raise ValueError("DOC format not supported. Please convert to DOCX.")

        else:
            raise ValueError(f"Unsupported file type: {filename}")

        _require_text(chunks)
        enhanced_logger.info(f"Successfully processed file: {filename}, created {len(chunks)} chunks.")
        return chunks

    except ValueError as ve:
        enhanced_logger.warning(
            "File refused",
            extra_data={"filename": filename, "content_type": content_type, "error": str(ve)}
        )
        raise HTTPException(status_code=400, detail=str(ve))

    except Exception as e:
        tb_str = traceback.format_exc()
        error_type = type(e).__name__
        error_msg = str(e)
        
        enhanced_logger.error(
            f"FILE PROCESSING ERROR - {filename}",
            extra_data={
                "filename": filename,
                "content_type": content_type,
                "file_id": file_id,
                "use_multimodal": use_multimodal,
                "error_type": error_type,
                "error_message": error_msg,
                "traceback": tb_str
            },
            exc_info=e
        )
        enhanced_logger.exception(f"Full traceback for {filename}:", exc_info=e)

        raise HTTPException(
            status_code=500, 
            detail=f"Failed to process file: {filename} | Error: {error_type}: {error_msg}"
        )
