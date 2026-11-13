import io
import fitz
from logger import enhanced_logger

def extract_text_from_pdf(file_stream: io.BytesIO) -> str:
    """
    Extracts plain text from a PDF file using PyMuPDF.

    Args:
        file_stream: The PDF file stream.

    Returns:
        str: Extracted plain text from the entire PDF.
    """
    enhanced_logger.debug("Extracting text from PDF stream.")
    try:
        with fitz.open(stream=file_stream, filetype="pdf") as doc:
            full_text = ""
            for page_num, page in enumerate(doc):
                full_text += page.get_text()
                enhanced_logger.debug(f"Extracted text from page {page_num + 1}/{len(doc)}")
        enhanced_logger.info(f"Successfully extracted {len(full_text)} characters from PDF.")
        return full_text
    except Exception as e:
        enhanced_logger.exception("Failed to extract text from PDF.", exc_info=e)
        raise Exception(f"Failed to extract text from PDF: {e}")
