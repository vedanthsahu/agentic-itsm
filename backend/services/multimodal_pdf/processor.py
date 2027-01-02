# -*- coding: utf-8 -*-
"""
Multimodal PDF Processor - Main Entry Point
Orchestrates the complete multimodal PDF processing pipeline.
"""

import asyncio
from typing import Dict, List, Tuple, Any, Optional
from services.multimodal_pdf.pdf_processor import (
    process_pdf,
    extract_hyperlinks,
    extract_all_pages,
    attach_hyperlink_metadata,
    generate_pdf_id_from_filename
)
from services.multimodal_pdf.icon_extractor import (
    create_enriched_text,
    substitute_icons_in_text,
    extract_big_images,
    IconInfo
)
from services.multimodal_pdf.summarizer import (
    describe_icons,
    summarize_images_async
)
from logger import enhanced_logger
from utils.errors import NoTextFound


async def process_multimodal_pdf(
    pdf_bytes: bytes,
    filename: str,
    file_id: str
) -> Dict[str, Any]:
    """
    Complete multimodal PDF processing pipeline.
    
    Args:
        pdf_bytes: PDF file as bytes
        filename: Original filename
        file_id: MongoDB file_id for this PDF
        
    Returns:
        Dictionary with:
        - chunks: List of enriched text chunks (with metadata)
        - tables: List of table chunks
        - page_images: Dict mapping page_number -> list of base64 images
        - page_image_descriptions: Dict mapping page_number -> list of descriptions
        - hyperlinks: Dict mapping source_page -> list of destination pages
        - pdf_id: LLM-friendly document identifier
        - unreadable_pages: Pages that have pictures but no text, such as scans
        - total_pages: Number of pages

    Raises:
        NoTextFound if no page has text.
    """
    enhanced_logger.info(f"Starting multimodal PDF processing for: {filename}")
    
    try:
        # Step 1: Generate PDF ID
        pdf_id = generate_pdf_id_from_filename(filename)
        
        # Step 2: Extract all pages for potential agentic fetching
        # (Pages are stored in GridFS, we just log the count)
        import fitz
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        total_pages = len(doc)
        doc.close()
        enhanced_logger.info(f"PDF has {total_pages} pages (stored in GridFS for on-demand extraction)")
        
        # Step 3: Extract hyperlinks
        enhanced_logger.info("Extracting hyperlinks...")
        hyperlinks = extract_hyperlinks(pdf_bytes)
        
        # Step 4: Extract inline icons with bounding boxes
        enhanced_logger.info("Extracting inline icons...")
        page_texts, icon_infos = create_enriched_text(pdf_bytes)
        # Checked before the steps that send pictures to a paid AI model
        if not any(text.strip() for text in page_texts.values()):
            raise NoTextFound("This PDF has no text that can be read. It may be a scan or a photo. "
                              "Please upload a version with selectable text.")
        
        # Step 5: Describe unique icons with GPT
        enhanced_logger.info("Describing inline icons with GPT...")
        icon_images = {icon_id: icon.image_base64 for icon_id, icon in icon_infos.items()}
        icon_contexts = {icon_id: (icon.text_before, icon.text_after) for icon_id, icon in icon_infos.items()}
        # Run synchronous LLM calls in executor to avoid blocking
        icon_descriptions = await asyncio.to_thread(describe_icons, icon_images, icon_contexts) if icon_images else {}
        
        # Step 6: Extract big images using PyMuPDF (faster & more robust than unstructured)
        enhanced_logger.info("Extracting big images with PyMuPDF...")
        page_images = extract_big_images(pdf_bytes)
        
        # Step 7: Process PDF with unstructured (for text chunking only)
        enhanced_logger.info("Processing PDF with unstructured for chunking...")
        texts, tables, _ = process_pdf(pdf_bytes, filename)  # Ignore unstructured images
        
        # === UPLOAD DIAGNOSTICS: Log chunk details ===
        enhanced_logger.info(f"[UPLOAD DIAG] Total pages in PDF: {total_pages}")
        enhanced_logger.info(f"[UPLOAD DIAG] Unstructured returned {len(texts)} text chunks")
        
        # Collect ALL pages covered by chunks (using covered_pages, not just page_number)
        all_covered_pages = set()
        for i, chunk in enumerate(texts):
            chunk_page = getattr(chunk.metadata, 'page_number', None)
            covered_pages = getattr(chunk.metadata, 'covered_pages', [])
            if covered_pages:
                all_covered_pages.update(covered_pages)
            elif chunk_page:
                all_covered_pages.add(chunk_page)
            
            chunk_text_preview = (chunk.text[:100] + '...') if hasattr(chunk, 'text') and len(chunk.text) > 100 else (chunk.text if hasattr(chunk, 'text') else str(chunk)[:100])
            enhanced_logger.debug(f"[UPLOAD DIAG] Chunk {i+1}: page_number={chunk_page}, covered_pages={covered_pages}, text='{chunk_text_preview}'")
        
        unique_pages_in_chunks = sorted(all_covered_pages)
        enhanced_logger.info(f"[UPLOAD DIAG] Unique pages covered by chunks: {unique_pages_in_chunks}")
        
        # Warn if chunks don't cover all pages
        if unique_pages_in_chunks:
            missing_pages = set(range(1, total_pages + 1)) - all_covered_pages
            if missing_pages:
                enhanced_logger.warning(
                    f"[UPLOAD DIAG] WARNING: Pages NOT covered by any chunk: {sorted(missing_pages)}. "
                    f"Image descriptions for these pages may not be retrievable!"
                )
        
        # Step 7: Substitute icons inline in text chunks
        enhanced_logger.info("Substituting icons inline in text chunks...")
        enriched_texts = []
        
        for text_chunk in texts:
            page_num = getattr(text_chunk.metadata, 'page_number', None)
            original_text = text_chunk.text if hasattr(text_chunk, 'text') else str(text_chunk)
            
            # Find icons that belong to this chunk's page
            chunk_icons = []
            for icon_id, icon in icon_infos.items():
                # Check if icon's context appears in this chunk
                if icon.text_before or icon.text_after:
                    context_in_chunk = (
                        (icon.text_before and icon.text_before in original_text) or
                        (icon.text_after and icon.text_after[:20] in original_text)
                    )
                    if context_in_chunk:
                        chunk_icons.append(icon)
            
            # Substitute icons inline
            if chunk_icons:
                enriched_text = substitute_icons_in_text(
                    original_text, chunk_icons, icon_descriptions
                )
                text_chunk.text = enriched_text
                enhanced_logger.debug(f"Chunk page {page_num}: {len(chunk_icons)} icons substituted")
            
            # Add file_id and pdf_id to chunk metadata
            text_chunk.metadata.file_id = file_id
            text_chunk.metadata.pdf_id = pdf_id
            
            enriched_texts.append(text_chunk)
        
        # Step 8: Attach hyperlink metadata to chunks
        enhanced_logger.info("Attaching hyperlink metadata...")
        enriched_texts = attach_hyperlink_metadata(enriched_texts, hyperlinks)
        
        # Step 10: Generate image descriptions using async OpenAI (much faster)
        enhanced_logger.info("Generating big image descriptions with async OpenAI...")
        page_image_descriptions = await summarize_images_async(page_images)
        
        # === UPLOAD DIAGNOSTICS: Log image extraction results ===
        pages_with_big_images = sorted(page_images.keys())
        enhanced_logger.info(f"[UPLOAD DIAG] Pages with big images extracted: {pages_with_big_images}")
        for page_num, imgs in page_images.items():
            enhanced_logger.debug(f"[UPLOAD DIAG] Page {page_num}: {len(imgs)} big image(s)")
        
        pages_with_descriptions = sorted(page_image_descriptions.keys())
        enhanced_logger.info(f"[UPLOAD DIAG] Pages with image descriptions generated: {pages_with_descriptions}")
        for page_num, descs in page_image_descriptions.items():
            for i, desc in enumerate(descs):
                desc_preview = (desc[:150] + '...') if len(desc) > 150 else desc
                enhanced_logger.debug(f"[UPLOAD DIAG] Page {page_num} Image {i+1}: {desc_preview}")
        
        # Final diagnostic summary
        enhanced_logger.info(
            f"[UPLOAD DIAG] SUMMARY: PDF={total_pages} pages, Chunks={len(texts)} (covering pages {unique_pages_in_chunks}), "
            f"Big images on pages {pages_with_big_images}, Descriptions for pages {pages_with_descriptions}"
        )
        
        enhanced_logger.info(
            f"Multimodal PDF processing complete: {len(enriched_texts)} text chunks, "
            f"{len(tables)} tables, {len(icon_infos)} icons, {len(page_images)} pages with images"
        )
        
        return {
            "chunks": enriched_texts,
            "tables": tables,
            "page_images": page_images,
            "page_image_descriptions": page_image_descriptions,
            "page_texts": page_texts,  # Pre-extracted page texts for fast retrieval
            "hyperlinks": hyperlinks,
            "pdf_id": pdf_id,
            "file_id": file_id,
            "unreadable_pages": [page for page in sorted(page_images) if not page_texts[page].strip()],
            "total_pages": total_pages
        }
        
    except NoTextFound:
        raise
    except Exception as e:
        import traceback
        tb_str = traceback.format_exc()
        enhanced_logger.error(
            f"MULTIMODAL PDF PROCESSING FAILED - {filename}",
            extra_data={
                "filename": filename,
                "file_id": file_id,
                "error_type": type(e).__name__,
                "error_message": str(e),
                "traceback": tb_str
            },
            exc_info=e
        )
        enhanced_logger.exception(f"Full traceback for multimodal PDF {filename}:", exc_info=e)
        raise RuntimeError(f"Multimodal PDF processing failed at step: {str(e)}") from e
