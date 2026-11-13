# -*- coding: utf-8 -*-
"""
Summarizer Module - Adapted for Main Project
- Describes images using GPT-5-mini for multimodal understanding
- Describes icons with context awareness
"""

import hashlib
from typing import List, Dict
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import HumanMessage
from langchain_core.output_parsers import StrOutputParser
from config import config
from logger import enhanced_logger


def summarize_images(images_b64: List[str], context: str = "", batch_size: int = 3) -> List[str]:
    """
    Describe images using GPT-5-mini multimodal model.
    
    Args:
        images_b64: List of base64-encoded images
        context: Optional context about the document
        batch_size: Number of images to process concurrently
        
    Returns:
        List of image descriptions
    """
    if not images_b64:
        return []
    
    enhanced_logger.info(f"Describing {len(images_b64)} images...")
    
    prompt_template = """Describe this image in detail. For context, this image is from a technical 
admin guide document about a security portal. Pay special attention to:
- Any icons (like settings gear, plus signs, menu icons) and describe what they represent
- UI elements and buttons
- Any text visible in the image
- Diagrams or workflows shown

Be specific and detailed as this description will be used for answering user questions."""

    messages = [
        (
            "user",
            [
                {"type": "text", "text": prompt_template},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/jpeg;base64,{image}"},
                },
            ],
        )
    ]
    
    prompt = ChatPromptTemplate.from_messages(messages)
    model = ChatOpenAI(model=config.MULTIMODAL_MODEL, temperature=0)
    chain = prompt | model | StrOutputParser()
    
    summaries = chain.batch(images_b64, {"max_concurrency": batch_size})
    enhanced_logger.info(f"Generated {len(summaries)} image descriptions")
    
    return summaries


async def summarize_images_async(
    page_images: Dict[int, List[str]], 
    max_concurrency: int = 10
) -> Dict[int, List[str]]:
    """
    Describe images using async OpenAI calls for much faster processing.
    
    Args:
        page_images: Dict mapping page_number -> list of base64 images
        max_concurrency: Maximum concurrent API calls
        
    Returns:
        Dict mapping page_number -> list of descriptions
    """
    import asyncio
    from openai import AsyncOpenAI
    
    if not page_images:
        return {}
    
    # Count total images
    total_images = sum(len(imgs) for imgs in page_images.values())
    enhanced_logger.info(f"Describing {total_images} big images with async OpenAI...")
    
    client = AsyncOpenAI()
    semaphore = asyncio.Semaphore(max_concurrency)
    
    prompt_text = """Describe this image concisely. This is from a technical admin guide.
                    Focus on:
                    - Key UI elements: buttons, icons (gear, plus, menu), and their functions
                    - Visible text labels and headings
                    - Main workflow or diagram structure

                    Be specific but brief - capture what's essential for answering questions about this interface/process.
                    """
    
    async def describe_single_image(image_b64: str) -> str:
        """Describe a single image with error handling."""
        async with semaphore:
            try:
                response = await client.chat.completions.create(
                    model=config.MULTIMODAL_MODEL,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt_text},
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:image/png;base64,{image_b64}"}
                                }
                            ]
                        }
                    ]
                )
                return response.choices[0].message.content.strip()
            except Exception as e:
                enhanced_logger.warning(f"Failed to describe image: {str(e)[:100]}")
                return "[Image description unavailable]"
    
    # Build tasks for all images
    tasks = []
    page_image_indices = []  # Track which page each task belongs to
    
    for page_num, images in page_images.items():
        for img_b64 in images:
            tasks.append(describe_single_image(img_b64))
            page_image_indices.append(page_num)
    
    # Run all descriptions in parallel
    descriptions = await asyncio.gather(*tasks)
    
    # Rebuild result dict
    result: Dict[int, List[str]] = {}
    for page_num, desc in zip(page_image_indices, descriptions):
        if page_num not in result:
            result[page_num] = []
        result[page_num].append(desc)
    
    enhanced_logger.info(f"Generated {len(descriptions)} image descriptions via async OpenAI")
    return result

def describe_icons(
    icon_images: Dict[str, str], 
    icon_contexts: Dict[str, tuple] = None,
    batch_size: int = 3
) -> Dict[str, str]:
    """
    Describe inline icons using GPT-5-mini with their text context.
    Uses SHA-256 hashing to deduplicate identical images before LLM calls.
    
    Args:
        icon_images: Dict mapping icon_id -> base64 image
        icon_contexts: Optional dict mapping icon_id -> (text_before, text_after)
        batch_size: Number of icons to process concurrently
        
    Returns:
        Dict mapping icon_id -> description
    """
    if not icon_images:
        return {}
    
    enhanced_logger.info(f"Describing {len(icon_images)} inline icons...")
    
    # Step 1: Compute SHA-256 hash for each image and deduplicate
    hash_to_icon_id: Dict[str, str] = {}
    unique_icons: Dict[str, str] = {}
    icon_id_to_hash: Dict[str, str] = {}
    
    for icon_id, image_b64 in icon_images.items():
        img_hash = hashlib.sha256(image_b64.encode()).hexdigest()
        icon_id_to_hash[icon_id] = img_hash
        
        if img_hash not in hash_to_icon_id:
            hash_to_icon_id[img_hash] = icon_id
            unique_icons[icon_id] = image_b64
    
    enhanced_logger.debug(f"Found {len(unique_icons)} unique icons (deduplicated from {len(icon_images)})")
    
    # Step 2: Get descriptions for unique icons only
    unique_descriptions: Dict[str, str] = {}
    unique_icon_ids = list(unique_icons.keys())
    
    model = ChatOpenAI(model=config.MULTIMODAL_MODEL, temperature=0)
    
    for i in range(0, len(unique_icon_ids), batch_size):
        batch_ids = unique_icon_ids[i:i + batch_size]
        
        for icon_id in batch_ids:
            image_b64 = unique_icons[icon_id]
            
            # Build context-aware prompt
            context_info = ""
            if icon_contexts and icon_id in icon_contexts:
                text_before, text_after = icon_contexts[icon_id]
                if text_before or text_after:
                    context_info = f"""
This icon appears in the document between:
- Text BEFORE: "{text_before if text_before else '(start of line)'}"
- Text AFTER: "{text_after if text_after else '(end of line)'}"

Use this context to understand what the icon represents.
"""
            
            prompt_text = f"""Describe this icon briefly (1-2 sentences max). This is an inline icon 
from a technical admin guide document.
{context_info}
Focus on:
1. What type of icon/symbol this is (gear, menu, button, etc.)
2. What it typically represents in a UI context

Respond with ONLY a brief description like "Settings gear icon" or "Menu hamburger button".
Do NOT include phrases like "This icon is" or "The image shows"."""

            messages = [
                HumanMessage(content=[
                    {"type": "text", "text": prompt_text},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{image_b64}"},
                    },
                ])
            ]
            
            try:
                response = model.invoke(messages)
                description = response.content.strip()
                # Sanitize description for Windows console (replace problematic unicode chars)
                description = description.replace('\u2011', '-')  # non-breaking hyphen
                description = description.replace('\u2013', '-')  # en dash
                description = description.replace('\u2014', '-')  # em dash
                description = description.replace('\u2018', "'")  # left single quote
                description = description.replace('\u2019', "'")  # right single quote
                description = description.replace('\u201c', '"')  # left double quote
                description = description.replace('\u201d', '"')  # right double quote
                unique_descriptions[icon_id] = description
                # Use ascii-safe logging
                safe_desc = description.encode('ascii', 'replace').decode('ascii')
                enhanced_logger.debug(f"{icon_id}: {safe_desc}")
            except Exception as e:
                enhanced_logger.warning(f"Error describing {icon_id}, skipping: {str(e)[:100]}")
                unique_descriptions[icon_id] = "icon"
                continue  # Continue processing other icons
    
    # Step 3: Map descriptions back to ALL icon_ids using hash lookup
    results: Dict[str, str] = {}
    hash_to_description: Dict[str, str] = {}
    
    for icon_id, description in unique_descriptions.items():
        img_hash = icon_id_to_hash[icon_id]
        hash_to_description[img_hash] = description
    
    for icon_id in icon_images.keys():
        img_hash = icon_id_to_hash[icon_id]
        results[icon_id] = hash_to_description.get(img_hash, "icon")
    
    enhanced_logger.info(f"Generated {len(unique_descriptions)} unique descriptions, mapped to {len(results)} icons")
    
    return results


