from logger import enhanced_logger
from typing import List, Dict
import re
from langchain_text_splitters import RecursiveCharacterTextSplitter
from config import config

def chunk_text_by_newlines(text: str, chunk_size: int = None, overlap: int = None, 
                          preserve_structure: bool = True) -> List[str]:
    # Use config values if not explicitly provided
    if chunk_size is None:
        chunk_size = config.CHUNK_SIZE
    if overlap is None:
        overlap = config.CHUNK_OVERLAP
    """
    Enhanced text chunking function that preserves document structure like tables, headers, and lists.
    This is a drop-in replacement for the original chunk_text_by_newlines function.
    
    Args:
        text (str): The full document text.
        chunk_size (int): Maximum size of each text chunk.
        overlap (int): Number of overlapping characters between consecutive chunks.
        preserve_structure (bool): Whether to use advanced structure preservation (default: True).
    
    Returns:
        List[str]: A list of text chunks.
    """
    enhanced_logger.debug(f"Chunking text of length {len(text)} with chunk_size={chunk_size} and overlap={overlap}")
    
    if preserve_structure:
        # Use the advanced structure-aware chunking approach
        chunks = _chunk_with_structure(text, chunk_size, overlap)
    else:
        # Use the simpler approach
        chunks = _chunk_simple(text, chunk_size, overlap)
    
    enhanced_logger.info(f"Successfully chunked text into {len(chunks)} chunks.")
    return chunks

def _chunk_simple(text: str, chunk_size: int, overlap: int) -> List[str]:
    """
    Simple chunking approach using recursive character splitting with basic preprocessing.
    
    Args:
        text (str): The full document text.
        chunk_size (int): Maximum size of each text chunk.
        overlap (int): Number of overlapping characters between consecutive chunks.
    
    Returns:
        List[str]: A list of text chunks.
    """
    # Basic preprocessing
    processed_text = _preprocess_text_simple(text)
    
    # Create a recursive character splitter
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=overlap,
        length_function=len,
        separators=[
            "\n\n\n",  # Triple line breaks (major sections)
            "\n\n",    # Double line breaks (paragraphs)
            "\n",      # Single line breaks
            ". ",      # Sentence endings
            "! ",      # Exclamation marks
            "? ",      # Question marks
            "; ",      # Semicolons
            ", ",      # Commas
            " ",       # Spaces
            ""         # Character level (last resort)
        ]
    )
    
    # Split the text
    return text_splitter.split_text(processed_text)

def _chunk_with_structure(text: str, chunk_size: int, overlap: int) -> List[str]:
    """
    Advanced chunking with structure awareness for headers, tables, and lists.
    
    Args:
        text (str): The full document text.
        chunk_size (int): Maximum size of each text chunk.
        overlap (int): Number of overlapping characters between consecutive chunks.
    
    Returns:
        List[str]: A list of text chunks.
    """
    # Extract and preserve tables
    processed_text, table_info = _extract_and_mark_tables(text)
    
    # Split by major sections first (headers)
    sections = _split_by_headers(processed_text)
    
    # Now process each section
    all_chunks = []
    
    for section in sections:
        if section.strip():
            # Use recursive character splitting for each section
            text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=chunk_size,
                chunk_overlap=overlap,
                length_function=len,
                separators=[
                    "\n\n\n",  # Triple line breaks
                    "\n\n",    # Double line breaks
                    "\n",      # Single line breaks
                    ". ",      # Sentence endings
                    "! ",      # Exclamation marks
                    "? ",      # Question marks
                    "; ",      # Semicolons
                    ", ",      # Commas
                    " ",       # Spaces
                    ""         # Character level
                ]
            )
            
            section_chunks = text_splitter.split_text(section)
            all_chunks.extend(section_chunks)
    
    # Clean up table markers
    final_chunks = _clean_table_markers(all_chunks, table_info)
    
    return final_chunks

def _preprocess_text_simple(text: str) -> str:
    """
    Basic text preprocessing for simple chunking.
    
    Args:
        text (str): Original text
    
    Returns:
        str: Processed text with normalized whitespace
    """
    # Normalize whitespace
    text = re.sub(r'\r\n', '\n', text)  # Normalize line endings
    text = re.sub(r'\t', '    ', text)   # Convert tabs to spaces
    text = re.sub(r' +', ' ', text)     # Multiple spaces to single space
    
    return text.strip()

def _extract_and_mark_tables(text: str) -> tuple:
    """
    Extract tables from text and mark them for preservation.
    
    Args:
        text (str): Original text
    
    Returns:
        tuple: (processed_text, table_info)
    """
    table_pattern = r'(\|.*\|[\r\n]+[\s\|\-+:]+[\r\n]+(\|.*\|[\r\n]+)+)'
    tables = re.finditer(table_pattern, text, re.MULTILINE)
    
    table_info = []
    processed_text = text
    
    # Process from end to beginning to avoid offset issues
    for match in list(tables)[::-1]:
        table_text = match.group(0)
        start_pos = match.start()
        end_pos = match.end()
        
        # Store table info
        table_id = f"TABLE_{len(table_info)}"
        table_info.append({
            'id': table_id,
            'text': table_text,
            'start_pos': start_pos,
            'end_pos': end_pos
        })
        
        # Replace with marker
        processed_text = (
            processed_text[:start_pos] + 
            f"\n=== {table_id} ===\n" + 
            processed_text[end_pos:]
        )
    
    return processed_text, table_info

def _split_by_headers(text: str) -> List[str]:
    """
    Split text by markdown headers to preserve document structure.
    
    Args:
        text (str): Text to split
    
    Returns:
        List[str]: List of text sections
    """
    # Split by markdown headers
    sections = re.split(r'(^#{1,6}\s+.+$)', text, flags=re.MULTILINE)
    
    result = []
    current_section = ""
    
    for i in range(len(sections)):
        if i % 2 == 1:  # This is a header
            # Add the previous section if it exists
            if current_section.strip():
                result.append(current_section.strip())
                current_section = ""
            # Start new section with header
            current_section = sections[i]
        else:  # This is content
            current_section += sections[i]
    
    # Add the last section
    if current_section.strip():
        result.append(current_section.strip())
    
    return result if result else [text]

def _clean_table_markers(chunks: List[str], table_info: List[Dict]) -> List[str]:
    """
    Replace table markers with actual table content.
    
    Args:
        chunks (List[str]): List of text chunks with markers
        table_info (List[Dict]): Information about extracted tables
    
    Returns:
        List[str]: Cleaned chunks with actual table content
    """
    cleaned_chunks = []
    
    for chunk in chunks:
        # Find and replace table markers
        for table in table_info:
            table_id = table['id']
            table_text = table['text']
            chunk = chunk.replace(f"=== {table_id} ===", table_text)
        
        cleaned_chunks.append(chunk)
    
    return cleaned_chunks
