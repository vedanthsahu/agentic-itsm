# -*- coding: utf-8 -*-
"""
Multimodal RAG Tools
LangChain tools for agentic PDF page navigation.
"""

import asyncio
import threading
import re
from typing import List, Dict, Set, Any
from langchain.tools import tool
from services.page_content_service import _get_page_texts_from_db_sync
from logger import enhanced_logger


# Global cache to track fetched pages per session to avoid duplicates
_fetched_pages_cache: Dict[str, Set[tuple]] = {}


def _get_cache_key(session_id: str) -> str:
    """Get cache key for a session."""
    return f"session_{session_id}"


def _clear_cache(session_id: str):
    """Clear the fetched pages cache for a session."""
    cache_key = _get_cache_key(session_id)
    if cache_key in _fetched_pages_cache:
        del _fetched_pages_cache[cache_key]


def _normalize_page_numbers(page_numbers: Any) -> List[int]:
    """Normalize page numbers to a sorted, unique list of positive ints."""
    raw_items: List[Any]
    if isinstance(page_numbers, int):
        raw_items = [page_numbers]
    elif isinstance(page_numbers, (list, tuple, set)):
        raw_items = list(page_numbers)
    elif isinstance(page_numbers, str):
        raw_items = [page_numbers]
    else:
        raw_items = [page_numbers]

    normalized: Set[int] = set()

    for item in raw_items:
        if isinstance(item, int):
            normalized.add(item)
            continue
        if isinstance(item, float) and item.is_integer():
            normalized.add(int(item))
            continue
        if isinstance(item, str):
            text = item.strip()
            if not text:
                continue
            # Expand ranges like "3-7"
            for start, end in re.findall(r"(\d+)\s*-\s*(\d+)", text):
                start_num = int(start)
                end_num = int(end)
                step = 1 if start_num <= end_num else -1
                for num in range(start_num, end_num + step, step):
                    normalized.add(num)
            # Also capture standalone numbers
            for num in re.findall(r"\d+", text):
                normalized.add(int(num))
            continue
        try:
            normalized.add(int(item))
        except Exception:
            continue

    cleaned = [num for num in normalized if isinstance(num, int) and num > 0]
    return sorted(cleaned)


def create_fetch_pdf_pages_tool(session_id: str = "", pdf_id_to_file_id: Dict[str, str] = None):
    """
    Create a fetch_pdf_pages tool bound to a session.
    Handles async calls from sync tool context using proper event loop management.
    
    Args:
        session_id: Session ID for duplicate fetch tracking
        pdf_id_to_file_id: Mapping of pdf_name -> file_id for lookup
        
    Returns:
        LangChain tool function
    """
    pdf_id_to_file_id = pdf_id_to_file_id or {}
    
    def fetch_pdf_pages_sync(pdf_name: str, page_numbers: List[int]) -> str:
        """
        Fetch content from multiple specific pages in a PDF document.
        Use this tool when you need to look up content from specific pages,
        especially when following internal document references or hyperlinks.
        
        IMPORTANT: You can fetch multiple pages at once by providing a list.
        This is more efficient than fetching pages one at a time.
        
        Args:
            pdf_name: Name of the PDF document (e.g., "CP_CME_AdminGuide")
            page_numbers: List of page numbers to fetch content from (1-indexed), e.g. [67, 68, 99]
            
        Returns:
            Text content from all specified pages combined
        """
        try:
            raw_page_numbers = page_numbers
            page_numbers = _normalize_page_numbers(page_numbers)
            if not page_numbers:
                return "Error: No valid page numbers provided."
            
            # Look up file_id from pdf_name
            file_id = pdf_id_to_file_id.get(pdf_name)
            matched_pdf_id = None
            if not file_id:
                # Try partial match
                for pdf_id, fid in pdf_id_to_file_id.items():
                    if pdf_name.lower() in pdf_id.lower() or pdf_id.lower() in pdf_name.lower():
                        file_id = fid
                        matched_pdf_id = pdf_id
                        break
            
            if not file_id:
                return f"Error: Document '{pdf_name}' not found. Available documents: {list(pdf_id_to_file_id.keys())}"
            
            enhanced_logger.info(
                "[TOOL FETCH] Request received",
                extra_data={
                    "pdf_name": pdf_name,
                    "resolved_pdf_id": matched_pdf_id,
                    "file_id": file_id,
                    "raw_page_numbers": raw_page_numbers,
                    "normalized_pages": page_numbers,
                    "session_id": session_id or None
                }
            )

            # Filter out already-fetched pages
            pages_to_fetch = []
            already_fetched = []
            
            if session_id:
                cache_key = _get_cache_key(session_id)
                if cache_key not in _fetched_pages_cache:
                    _fetched_pages_cache[cache_key] = set()
                
                for page_num in page_numbers:
                    fetch_key = (file_id, page_num)
                    if fetch_key in _fetched_pages_cache[cache_key]:
                        already_fetched.append(page_num)
                    else:
                        pages_to_fetch.append(page_num)
                        _fetched_pages_cache[cache_key].add(fetch_key)
            else:
                pages_to_fetch = page_numbers
            
            pages_to_fetch = sorted(pages_to_fetch)
            already_fetched = sorted(already_fetched)

            if not pages_to_fetch:
                enhanced_logger.info(
                    "[TOOL FETCH] Skipping fetch; all pages already in context",
                    extra_data={
                        "pdf_name": pdf_name,
                        "file_id": file_id,
                        "already_fetched": already_fetched
                    }
                )
                return f"Content for pages {already_fetched} from document '{pdf_name}' is already in your context. Do not fetch them again."
            
            enhanced_logger.info(
                f"[TOOL FETCH] Fetching pages {pages_to_fetch} from '{pdf_name}' (file_id: {file_id})"
            )
            
            # Try MongoDB lookup first (fast path)
            page_texts = _get_page_texts_from_db_sync(file_id, pages_to_fetch)
            
            if page_texts:
                found_pages = sorted(page_texts.keys())
                missing_pages = [p for p in pages_to_fetch if p not in page_texts]
                # Build result from MongoDB data
                result_parts = [f"=== Content from Document: {pdf_name} ===\n"]
                
                for page_num in pages_to_fetch:
                    if page_num in page_texts:
                        result_parts.append(f"\n=== Page {page_num} ===\n")
                        result_parts.append(page_texts[page_num])
                    else:
                        result_parts.append(f"\n=== Page {page_num} ===\n")
                        result_parts.append(f"[Page {page_num} content not found in database]\n")
                
                result = "".join(result_parts)
                
                if already_fetched:
                    result += f"\n\n[Note: Pages {already_fetched} were already in your context and not re-fetched]"
                
                enhanced_logger.info(
                    f"[TOOL FETCH] SUCCESS: Retrieved {len(page_texts)} pages from '{pdf_name}' via MongoDB",
                    extra_data={
                        "pdf_name": pdf_name,
                        "file_id": file_id,
                        "requested_pages": pages_to_fetch,
                        "found_pages": found_pages,
                        "missing_pages": missing_pages
                    }
                )
                return result
            
            # Fallback: Extract from GridFS (slow path)
            enhanced_logger.info(
                f"[TOOL FETCH] Pages not in DB, falling back to GridFS for '{pdf_name}'",
                extra_data={
                    "pdf_name": pdf_name,
                    "file_id": file_id,
                    "requested_pages": pages_to_fetch
                }
            )
            from services.page_content_service import _extract_pages_from_gridfs_sync
            
            content = _extract_pages_from_gridfs_sync(file_id, pages_to_fetch)
            
            if "Error" in content:
                return content
            
            result = f"=== Content from Document: {pdf_name} ===\n"
            result += content
            
            if already_fetched:
                result += f"\n\n[Note: Pages {already_fetched} were already in your context and not re-fetched]"
            
            enhanced_logger.info(
                f"[TOOL FETCH] SUCCESS: Retrieved {len(pages_to_fetch)} pages from '{pdf_name}' via GridFS",
                extra_data={
                    "pdf_name": pdf_name,
                    "file_id": file_id,
                    "requested_pages": pages_to_fetch
                }
            )
            return result
                
        except Exception as e:
            enhanced_logger.exception(f"Error in fetch_pdf_pages tool", exc_info=e)
            return f"Error: Failed to fetch page content: {str(e)}"
    
    # Create tool with proper metadata
    return tool(fetch_pdf_pages_sync)


def get_tools(session_id: str = "", pdf_id_to_file_id: Dict[str, str] = None) -> List:
    """
    Get all available tools for the agent.
    
    Args:
        session_id: Optional session ID for duplicate fetch tracking
        pdf_id_to_file_id: Mapping of pdf_name -> file_id for lookup
        
    Returns:
        List of LangChain tools
    """
    return [create_fetch_pdf_pages_tool(session_id, pdf_id_to_file_id)]


def clear_session_cache(session_id: str):
    """Clear the cache for a specific session (call this when session ends)."""
    _clear_cache(session_id)
