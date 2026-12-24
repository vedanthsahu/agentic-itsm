# -*- coding: utf-8 -*-
"""
PDF Processor Module - Adapted for Main Project
- Uses unstructured for PDF partitioning (text, tables, images)
- Uses PyMuPDF (fitz) for extracting hyperlink metadata
- Works with file bytes (from GridFS) instead of file paths
"""

import os
import re
import io
import tempfile
from typing import Dict, List, Tuple, Any, Optional
from pathlib import Path

# Handle truncated images in PDFs (common issue with large documents)
from PIL import ImageFile
ImageFile.LOAD_TRUNCATED_IMAGES = True

import fitz  # PyMuPDF
from unstructured.partition.pdf import partition_pdf
from logger import enhanced_logger


def generate_pdf_id_from_filename(filename: str) -> str:
    """
    Generate a PDF identifier from filename (for LLM-friendly tool calls).
    
    Args:
        filename: Original filename
        
    Returns:
        Identifier like "CP_CME_AdminGuide"
    """
    return Path(filename).stem


def extract_pdf_outline(pdf_bytes: bytes) -> Dict[int, str]:
    """
    Extract the PDF's built-in outline/bookmarks to build a page-to-section mapping.
    
    Args:
        pdf_bytes: PDF file as bytes
        
    Returns:
        Dictionary mapping page number (1-indexed) to section path string.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    toc = doc.get_toc()
    max_page = doc.page_count
    doc.close()
    
    if not toc:
        enhanced_logger.debug("No outline/bookmarks found in PDF - will use heuristic fallback")
        return {}
    
    enhanced_logger.debug(f"Found {len(toc)} outline entries")
    
    # Build page-to-section mapping
    page_to_section = {}
    current_hierarchy = {}
    
    sorted_toc = sorted(toc, key=lambda x: x[2])
    
    for level, title, page in sorted_toc:
        current_hierarchy[level] = title
        for deeper in list(current_hierarchy.keys()):
            if deeper > level:
                del current_hierarchy[deeper]
        
        path_parts = [current_hierarchy[l] for l in sorted(current_hierarchy.keys())]
        section_path = " > ".join(path_parts)
        page_to_section[page] = section_path
    
    # Fill in gaps
    last_section = ""
    filled_page_to_section = {}
    
    for page_num in range(1, max_page + 1):
        if page_num in page_to_section:
            last_section = page_to_section[page_num]
        filled_page_to_section[page_num] = last_section
    
    enhanced_logger.debug(f"Built section mapping for {max_page} pages")
    return filled_page_to_section


def extract_section_hierarchy_heuristic(chunk: Any) -> str:
    """
    FALLBACK: Extract hierarchical section path from chunk metadata using heuristics.
    """
    orig_elements = getattr(chunk.metadata, 'orig_elements', None)
    if not orig_elements:
        return ""
    
    ACTION_VERBS = {
        'click', 'select', 'enter', 'type', 'go', 'open', 'close', 'save', 
        'delete', 'add', 'remove', 'create', 'update', 'edit', 'configure',
        'download', 'upload', 'install', 'copy', 'paste', 'drag', 'drop',
        'navigate', 'scroll', 'expand', 'collapse', 'enable', 'disable',
        'assign', 'attach', 'follow', 'see', 'refer', 'check', 'verify',
        'make', 'set', 'get', 'use', 'run', 'start', 'stop', 'shows',
        'appears', 'opens', 'closes', 'includes', 'contains', 'requires'
    }
    
    def is_valid_section_title(text: str) -> bool:
        text_lower = text.lower()
        words = text_lower.split()
        
        if re.match(r'^[a-z]\.\s', text_lower) or re.match(r'^\d+\.\s', text_lower):
            return False
        if re.match(r'^n\s+', text_lower):
            return False
        if re.match(r'^[ivxlcdm]+\.\s', text_lower):
            return False
            
        for word in words:
            clean_word = re.sub(r'[^\w]', '', word)
            if clean_word in ACTION_VERBS:
                return False
        
        if len(text) > 50:
            return False
            
        if 'http' in text_lower or '://' in text_lower or '\\' in text:
            return False
            
        alpha_ratio = sum(1 for c in text if c.isalpha()) / max(len(text), 1)
        if alpha_ratio < 0.5:
            return False
            
        if re.match(r'^\d{1,2}\s+(January|February|March|April|May|June|July|August|September|October|November|December)', text, re.IGNORECASE):
            return False
        if re.match(r'^\d{4}$', text.strip()):
            return False
            
        return True
    
    titles = []
    for el in orig_elements:
        el_type = str(type(el).__name__)
        if el_type == "Title" or "Title" in el_type:
            title_text = el.text.strip() if hasattr(el, 'text') else str(el)
            title_text = re.sub(r'\s*on\s*page\s*\d+', '', title_text, flags=re.IGNORECASE).strip()
            title_text = re.sub(r'\s+', ' ', title_text)
            
            if title_text and is_valid_section_title(title_text):
                if not titles or titles[-1] != title_text:
                    titles.append(title_text)
    
    hierarchy = titles[-3:] if len(titles) > 3 else titles
    return " > ".join(hierarchy) if hierarchy else ""


def extract_all_pages(pdf_bytes: bytes) -> Dict[int, str]:
    """
    Extract full text content from all pages of a PDF using PyMuPDF.
    
    Args:
        pdf_bytes: PDF file as bytes
        
    Returns:
        Dictionary mapping page number (1-indexed) to text content
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages_content: Dict[int, str] = {}
    
    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text")
        pages_content[page_num + 1] = text
    
    doc.close()
    enhanced_logger.info(f"Extracted content from {len(pages_content)} pages")
    return pages_content


def extract_hyperlinks(pdf_bytes: bytes) -> Dict[int, List[int]]:
    """
    Extract internal hyperlinks from a PDF using PyMuPDF.
    
    Args:
        pdf_bytes: PDF file as bytes
        
    Returns:
        Dictionary mapping source page (1-indexed) to list of destination pages (1-indexed)
    """
    hyperlinks: Dict[int, List[int]] = {}
    
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    
    for page_num in range(len(doc)):
        page = doc[page_num]
        links = page.get_links()
        
        page_destinations = []
        for link in links:
            if link.get("kind") == fitz.LINK_GOTO:
                dest_page = link.get("page")
                if dest_page is not None:
                    page_destinations.append(dest_page + 1)
        
        if page_destinations:
            hyperlinks[page_num + 1] = list(set(page_destinations))
            enhanced_logger.debug(f"Page {page_num + 1} links to pages: {hyperlinks[page_num + 1]}")
    
    doc.close()
    enhanced_logger.info(f"Found hyperlinks on {len(hyperlinks)} pages")
    return hyperlinks


def process_pdf(pdf_bytes: bytes, filename: str = "document.pdf") -> Tuple[List[Any], List[Any], Dict[int, List[str]]]:
    """
    Process a PDF using unstructured to extract text, tables, and images.
    
    Args:
        pdf_bytes: PDF file as bytes
        filename: Original filename (for logging)
        
    Returns:
        Tuple of (text_chunks, tables, page_images)
        where page_images maps PAGE NUMBER to list of base64 images from that page
    """
    import traceback
    
    enhanced_logger.info(f"Processing PDF with unstructured: {filename}")
    enhanced_logger.debug(f"PDF bytes size: {len(pdf_bytes)} bytes")
    
    tmp_path = None
    
    try:
        # Step 1: Extract PDF outline for section mapping
        enhanced_logger.debug("Step 1: Extracting PDF outline...")
        outline_sections = extract_pdf_outline(pdf_bytes)
        use_outline = len(outline_sections) > 0
        enhanced_logger.debug(f"Outline extraction complete: {len(outline_sections)} sections")
        
        # Step 2: Write to temp file for unstructured (it needs a file path)
        enhanced_logger.debug("Step 2: Creating temporary file...")
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
                tmp_file.write(pdf_bytes)
                tmp_path = tmp_file.name
            enhanced_logger.debug(f"Temp file created: {tmp_path}")
        except Exception as tmp_error:
            enhanced_logger.error(
                f"TEMP FILE CREATION FAILED",
                extra_data={
                    "error_type": type(tmp_error).__name__,
                    "error_message": str(tmp_error),
                    "traceback": traceback.format_exc()
                }
            )
            raise RuntimeError(f"Failed to create temp file: {tmp_error}") from tmp_error
        
        # Step 3: Run unstructured partition_pdf
        enhanced_logger.debug("Step 3: Running partition_pdf...")
        try:
            chunks = partition_pdf(
                filename=tmp_path,
                infer_table_structure=True,
                strategy="fast",
                extract_images_in_pdf=False,
                extract_image_block_to_payload=False,
                chunking_strategy="by_title",
                max_characters=5000,
                combine_text_under_n_chars=1500,
                new_after_n_chars=4000,
            )
            enhanced_logger.debug(f"partition_pdf complete: {len(chunks)} raw chunks")
        except Exception as partition_error:
            enhanced_logger.error(
                f"PARTITION_PDF FAILED",
                extra_data={
                    "filename": filename,
                    "tmp_path": tmp_path,
                    "error_type": type(partition_error).__name__,
                    "error_message": str(partition_error),
                    "traceback": traceback.format_exc()
                }
            )
            raise RuntimeError(f"partition_pdf failed: {partition_error}") from partition_error
        
        enhanced_logger.info(f"Extracted {len(chunks)} chunks")
        
        # Step 4: Process chunks
        enhanced_logger.debug("Step 4: Processing chunks...")
        tables = []
        texts = []
        page_images: Dict[int, List[str]] = {}
        
        for chunk in chunks:
            chunk_type = str(type(chunk))
            if "Table" in chunk_type:
                tables.append(chunk)
            elif "CompositeElement" in chunk_type:
                page_num = getattr(chunk.metadata, 'page_number', None)
                
                # Extract ALL page numbers this chunk covers from orig_elements
                chunk_els = getattr(chunk.metadata, 'orig_elements', [])
                covered_pages = set()
                if page_num:
                    covered_pages.add(page_num)
                for el in chunk_els:
                    el_page = getattr(el.metadata, 'page_number', None) if hasattr(el, 'metadata') else None
                    if el_page:
                        covered_pages.add(el_page)
                
                # Store covered_pages as a sorted list in metadata
                chunk.metadata.covered_pages = sorted(covered_pages) if covered_pages else [page_num] if page_num else []
                
                # Assign section path
                if use_outline and page_num and page_num in outline_sections:
                    section_path = outline_sections[page_num]
                else:
                    section_path = extract_section_hierarchy_heuristic(chunk)
                
                chunk.metadata.section_path = section_path
                texts.append(chunk)
                
                # Extract images from this chunk and associate with PAGE
                chunk_els = getattr(chunk.metadata, 'orig_elements', [])
                for el in chunk_els:
                    if "Image" in str(type(el)):
                        if hasattr(el.metadata, 'image_base64') and el.metadata.image_base64:
                            img_b64 = el.metadata.image_base64
                            
                            if page_num:
                                if page_num not in page_images:
                                    page_images[page_num] = []
                                page_images[page_num].append(img_b64)
        
        enhanced_logger.info(f"Found {len(texts)} text chunks, {len(tables)} tables, {len(page_images)} pages with images")
        return texts, tables, page_images
        
    except Exception as e:
        enhanced_logger.error(
            f"PROCESS_PDF FAILED - {filename}",
            extra_data={
                "filename": filename,
                "tmp_path": tmp_path,
                "error_type": type(e).__name__,
                "error_message": str(e),
                "traceback": traceback.format_exc()
            },
            exc_info=e
        )
        raise
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
                enhanced_logger.debug(f"Temp file cleaned up: {tmp_path}")
            except Exception as cleanup_error:
                enhanced_logger.warning(f"Failed to clean up temp file {tmp_path}: {cleanup_error}")


def attach_hyperlink_metadata(
    chunks: List[Any], 
    hyperlinks: Dict[int, List[int]]
) -> List[Any]:
    """
    Attach hyperlink destination pages as metadata to chunks.
    
    Args:
        chunks: List of unstructured chunks
        hyperlinks: Dictionary mapping source page to destination pages
        
    Returns:
        Chunks with linked_page_ids metadata attached
    """
    for chunk in chunks:
        page_num = getattr(chunk.metadata, 'page_number', None)
        
        if page_num and page_num in hyperlinks:
            chunk.metadata.linked_page_ids = hyperlinks[page_num]
        else:
            chunk.metadata.linked_page_ids = []
    
    return chunks


