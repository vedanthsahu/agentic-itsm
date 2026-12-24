import docx
import tempfile
from logger import enhanced_logger
import os

def extract_text_from_docx(file_bytes: bytes) -> str:
    """
    Extracts plain text from a DOCX file.

    Args:
        file_bytes: The DOCX file as bytes.

    Returns:
        str: Extracted plain text.
    """
    enhanced_logger.debug("Extracting text from DOCX bytes.")
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".docx") as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name
        doc = docx.Document(tmp_path)
        os.remove(tmp_path)
        full_text = "\n".join([p.text for p in doc.paragraphs if p.text.strip()])
        enhanced_logger.info(f"Successfully extracted {len(full_text)} characters from DOCX.")
        return full_text
    except Exception as e:
        enhanced_logger.exception("Failed to extract text from DOCX.", exc_info=e)
        raise Exception(f"Failed to extract text from DOCX: {e}")