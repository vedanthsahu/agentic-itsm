# -*- coding: utf-8 -*-
"""
Icon Extractor Module - Adapted for Main Project
Uses PyMuPDF bounding boxes to detect inline icons and correlate them with text positions.
"""

import base64
import re
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional
import fitz  # PyMuPDF
from logger import enhanced_logger


@dataclass
class IconInfo:
    """Information about an inline icon."""
    icon_id: str
    xref: int
    rect: fitz.Rect
    image_base64: str
    text_before: str
    text_after: str


@dataclass
class TextSpan:
    """A text span with position information."""
    text: str
    bbox: Tuple[float, float, float, float]
    line_y: float


def extract_image_base64(doc: fitz.Document, xref: int) -> str:
    """Extract an image as base64 string from PDF."""
    try:
        base_image = doc.extract_image(xref)
        image_bytes = base_image["image"]
        return base64.b64encode(image_bytes).decode("utf-8")
    except Exception as e:
        enhanced_logger.debug(f"Could not extract image xref={xref}: {e}")
        return ""


def get_text_spans_from_page(page: fitz.Page) -> List[TextSpan]:
    """Extract all text spans with their bounding boxes from a page."""
    spans = []
    text_dict = page.get_text("dict")
    
    for block in text_dict.get("blocks", []):
        if "lines" not in block:
            continue
        for line in block["lines"]:
            for span in line["spans"]:
                text = span["text"].strip()
                if text:
                    bbox = span["bbox"]
                    line_y = (bbox[1] + bbox[3]) / 2
                    spans.append(TextSpan(
                        text=text,
                        bbox=tuple(bbox),
                        line_y=line_y
                    ))
    
    return spans


def get_inline_images_from_page(
    doc: fitz.Document, 
    page: fitz.Page, 
    max_icon_size: float = 50.0
) -> List[Dict]:
    """Extract inline images (small icons) from a page with their positions."""
    icons = []
    images = page.get_images(full=True)
    
    for img in images:
        xref = img[0]
        try:
            rects = page.get_image_rects(xref)
            for rect in rects:
                if rect.width <= max_icon_size and rect.height <= max_icon_size:
                    image_b64 = extract_image_base64(doc, xref)
                    if image_b64:
                        icons.append({
                            "xref": xref,
                            "rect": rect,
                            "image_base64": image_b64
                        })
        except Exception as e:
            enhanced_logger.debug(f"Could not get rect for image xref={xref}: {e}")
    
    return icons


def find_text_context_for_icon(
    icon_rect: fitz.Rect, 
    text_spans: List[TextSpan],
    vertical_tolerance: float = 10.0
) -> Tuple[str, str]:
    """Find the text that appears immediately before and after an icon."""
    icon_center_y = (icon_rect.y0 + icon_rect.y1) / 2
    
    same_line_spans = []
    for span in text_spans:
        if abs(span.line_y - icon_center_y) <= vertical_tolerance:
            same_line_spans.append(span)
    
    same_line_spans.sort(key=lambda s: s.bbox[0])
    
    text_before = []
    text_after = []
    
    for span in same_line_spans:
        span_x1 = span.bbox[2]
        span_x0 = span.bbox[0]
        
        if span_x1 < icon_rect.x0:
            text_before.append(span.text)
        elif span_x0 > icon_rect.x1:
            text_after.append(span.text)
    
    return " ".join(text_before), " ".join(text_after)


def create_enriched_text(
    pdf_bytes: bytes,
    page_numbers: Optional[List[int]] = None
) -> Tuple[Dict[int, str], Dict[str, IconInfo]]:
    """
    Extract text from PDF with inline icons detected and cataloged.
    
    Args:
        pdf_bytes: PDF file as bytes
        page_numbers: List of page numbers to process (1-indexed). If None, process all pages.
        
    Returns:
        Tuple of:
        - Dict mapping page_num -> raw text
        - Dict mapping icon_id -> IconInfo (with image and context)
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    
    if page_numbers is None:
        page_numbers = list(range(1, len(doc) + 1))
    
    page_texts = {}
    all_icons = {}
    icon_counter = 0
    
    for page_num in page_numbers:
        if page_num < 1 or page_num > len(doc):
            continue
        
        page = doc[page_num - 1]
        raw_text = page.get_text()
        text_spans = get_text_spans_from_page(page)
        icons = get_inline_images_from_page(doc, page)
        
        page_texts[page_num] = raw_text
        
        for icon in icons:
            icon_counter += 1
            icon_id = f"ICON_{icon_counter}"
            
            text_before, text_after = find_text_context_for_icon(
                icon["rect"], text_spans
            )
            
            icon_info = IconInfo(
                icon_id=icon_id,
                xref=icon["xref"],
                rect=icon["rect"],
                image_base64=icon["image_base64"],
                text_before=text_before,
                text_after=text_after
            )
            all_icons[icon_id] = icon_info
    
    doc.close()
    enhanced_logger.info(f"Extracted {len(page_texts)} pages, {len(all_icons)} inline icons")
    return page_texts, all_icons


def fuzzy_regex(text: str) -> str:
    """Escape text for regex but replace whitespace sequences with \\s+."""
    if not text:
        return ""
    
    escaped = re.escape(text)
    fuzzy = re.sub(r'(\\ )+|(\\n)+|(\\r)+', r'\\s+', escaped)
    return fuzzy


def substitute_icons_in_text(
    raw_text: str,
    icon_infos: List[IconInfo],
    icon_descriptions: Dict[str, str]
) -> str:
    """Substitute icon descriptions directly into text using positional anchors."""
    if not icon_infos or not icon_descriptions:
        return raw_text
    
    result = raw_text
    substitutions_made = 0
    
    for icon in icon_infos:
        desc = icon_descriptions.get(icon.icon_id, None)
        if not desc:
            continue
            
        if not icon.text_before and not icon.text_after:
            continue
        
        desc = desc.strip().rstrip('.')
        formatted_desc = f"[{desc}]"
        substituted = False
        
        # Strategy 1: Both anchors available
        if icon.text_before and icon.text_after:
            before_fuzzy = fuzzy_regex(icon.text_before)
            after_start = icon.text_after[:15] if len(icon.text_after) > 15 else icon.text_after
            after_fuzzy = fuzzy_regex(after_start)
            pattern = f"({before_fuzzy})(\\s*)({after_fuzzy})"
            
            def replacer(m):
                return f"{m.group(1)} {formatted_desc} {m.group(3)}"
            
            new_result, count = re.subn(pattern, replacer, result, count=1)
            if count > 0:
                result = new_result
                substituted = True
        
        # Strategy 2: Only text_after
        if not substituted and icon.text_after:
            after_start = icon.text_after[:25] if len(icon.text_after) > 25 else icon.text_after
            after_fuzzy = fuzzy_regex(after_start)
            line_start_pattern = f"(^|\\n)(\\s*)({after_fuzzy})"
            
            def line_start_replacer(m):
                return f"{m.group(1)}{m.group(2)}{formatted_desc} {m.group(3)}"
            
            new_result, count = re.subn(line_start_pattern, line_start_replacer, result, count=1, flags=re.MULTILINE)
            if count > 0:
                result = new_result
                substituted = True
            else:
                simple_pattern = f"({after_fuzzy})"
                replacement = f"{formatted_desc} \\1"
                new_result, count = re.subn(simple_pattern, replacement, result, count=1)
                if count > 0:
                    result = new_result
                    substituted = True
        
        # Strategy 3: Only text_before
        if not substituted and icon.text_before:
            before_fuzzy = fuzzy_regex(icon.text_before)
            pattern = f"({before_fuzzy})"
            replacement = f"\\1 {formatted_desc}"
            new_result, count = re.subn(pattern, replacement, result, count=1)
            if count > 0:
                result = new_result
                substituted = True
        
        if substituted:
            substitutions_made += 1
    
    if substitutions_made > 0:
        enhanced_logger.debug(f"Made {substitutions_made} inline icon substitutions")
    
    return result


def extract_big_images(pdf_bytes: bytes, min_size: float = 50.0) -> Dict[int, List[str]]:
    """
    Extract large images (>50px) from PDF using PyMuPDF.
    These are separate from inline icons which are <=50px.
    
    Args:
        pdf_bytes: PDF file as bytes
        min_size: Minimum size threshold (images larger than this are extracted)
        
    Returns:
        Dict mapping page_number (1-indexed) -> list of base64 images
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page_images: Dict[int, List[str]] = {}
    total_images = 0
    
    for page_num in range(len(doc)):
        page = doc[page_num]
        images = page.get_images(full=True)
        
        for img in images:
            xref = img[0]
            try:
                rects = page.get_image_rects(xref)
                for rect in rects:
                    # Only extract BIG images (larger than icon size)
                    if rect.width > min_size and rect.height > min_size:
                        image_b64 = extract_image_base64(doc, xref)
                        if image_b64:
                            page_key = page_num + 1  # 1-indexed
                            if page_key not in page_images:
                                page_images[page_key] = []
                            page_images[page_key].append(image_b64)
                            total_images += 1
            except Exception as e:
                # Skip problematic images - don't fail the entire PDF
                enhanced_logger.debug(f"Skipping image xref={xref} on page {page_num + 1}: {e}")
                continue
    
    doc.close()
    enhanced_logger.info(f"Extracted {total_images} big images from {len(page_images)} pages")
    return page_images

