import json
from utils.confluence import get_confluence_client
from logger import enhanced_logger
from typing import Optional
from utils.llm_service import get_llm
from langchain_core.prompts import ChatPromptTemplate
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field
from services.reranker_service import rerank_documents
import re

class ConfluenceSearchIntent(BaseModel):
    """Structured extraction of user intent with semantic expansion."""
    
    # We ask for the core concept
    core_concept: str = Field(description="The main subject of the user's query (e.g., 'VPN Setup').")

    # We ask for specific keywords (exact matches expected in text)
    technical_phrases: list[str] = Field(
        description="List of domain-specific phrases (e.g., 'HRIS Policy', 'API Throttling'). Avoid generic single words like 'server' or 'error' unless attached to a code.",
        min_items=1,
        max_items=5
    )
    
    # We explicitly ask for 5 semantic variations
    related_concepts: list[str] = Field(
        description="Generate 5 synonyms or related terms to expand search coverage (e.g., if query is 'vacation', add 'PTO', 'leave', 'time off', 'holiday').",
        min_items=3,
        max_items=6
    )

def tokenize_for_title_search(text: str) -> list[str]:
    """
    Extract meaningful tokens for Confluence title searching.
    - Removes tiny useless words
    - Keeps product tokens like Backup, Agent, Deployment, Failure
    """
    if not text:
        return []

    tokens = re.findall(r"[A-Za-z0-9]+", text)

    stop = {
        "is", "are", "the", "a", "an", "for", "to", "of", "in", "on", "and",
        "issue", "problem", "help", "guide", "steps", "how"
    }

    cleaned = []
    for t in tokens:
        if len(t) <= 2:
            continue
        if t.lower() in stop:
            continue
        cleaned.append(t)

    # de-duplicate while preserving order
    return list(dict.fromkeys(cleaned))

async def search_confluence(query: str) -> Optional[str]:
    """
    Orchestrates the Confluence fallback:
1. Generate CQL keywords via LLM.
    2. Search Confluence.
    3. Fetch & Clean Content.
    4. **Re-rank Results.** (New Step)
    5. Synthesize answer via LLM.
    """
    try:
        confluence_client = get_confluence_client()
        llm = get_llm()
        # --- STEP 1: Intent & Semantic Extraction ---
        intent_prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a Confluence Search Expert. 
            User queries are often vague. Convert them into PRECISE PHRASES for a search engine.
            
            [[#TASK#]]
            Convert the user's vague query into highly effective Confluence search phrases that will MATCH page titles and key body terms.
            
            [[#OUTPUT#]]
            Return STRICT JSON only (no markdown, no commentary) matching this schema:
                {{
                "core_concept": string,
                "technical_phrases": [string, ...],
                "related_concepts": [string, ...]
                }}
                
            [[#RULES#]]
            1. NO STOPWORDS-only outputs (avoid filler like: is, are, the, for, how, issue, problem).
            2. NEVER output generic single words alone (bad: "agent", "failure", "endpoint", "deployment").
                Single words are allowed ONLY if they are a product name, unique acronym, or error code (e.g., "CVE-2024-xxxx", "ERR_POST_UPGRADE_FAILURE").
            3. PRIORITIZE TITLE MATCHING: 
                - Extract the most likely Confluence page title keywords from the query.
                - Keep original casing for product names (e.g., "Endpoint Agent", "Backup Agent").
            4. Prefer 2–5 word phrases that are search-friendly and unique.
            5. technical_phrases must be the BEST exact-match phrases (max 5).
            6. related_concepts must be close variants users might write (3–6), not random synonyms.
            
            [[#QUALITY CHECKS#]]
            - Every phrase must be meaningful alone.
            - No duplicates.
            - No empty strings.
            - If the query mentions a product + symptom, include both (e.g., "Backup Agent Deployment Failure").
            
            1. [[#EXAMPLES#]]
            User: "Acme Backup Agent Deployment Failure"
            "core_concept": "Acme Backup Agent Deployment Failure",
            "technical_phrases":
                "Acme Backup Agent"
                "Backup Agent Deployment Failure"
                "Endpoint Agent Deployment Failure"
            "related_concepts":
                "Backup Agent install failure"
                "Backup Agent deployment issue"
                "Endpoint Agent agent deployment"
                "Backup Agent not installing"
                "Acme Backup Agent failure"
            
            2. [[#EXAMPLES#]]
            User: "CloudGateway Gateway Running Unsupported Version"
            "core_concept": "CloudGateway Gateway Unsupported Version",
            "technical_phrases": 
                "CloudGateway Gateway Unsupported Version",
                "Gateway Running Unsupported Version",
                "CloudGateway Unsupported Version"
            
            "related_concepts":
                "CloudGateway Gateway version not supported",
                "CloudGateway gateway upgrade required",
                "unsupported gateway software version",
                "CloudGateway gateway compatibility issue",
                "CloudGateway gateway version mismatch"
                
            3. [[#EXAMPLES#]]
            User: "Mail Gateway – SharePoint File Scan Delay"
            "core_concept": "Mail Gateway SharePoint File Scan Delays",
            "technical_phrases": 
                "Mail Gateway SharePoint File Scan Delays",
                "SharePoint File Scan Delay",
                "Mail Gateway SharePoint File Scan Delays",
            
            "related_concepts":
                "SharePoint attachment scan delay",
                "Mail Gateway file scanning latency",
                "SharePoint file scan taking long time",
                "Mail Gateway SharePoint scanning slow",
                "SharePoint scan queue delay"
            
            """),
            ("human", "{question}")
        ])
        # Use structured output to force the semantic generation
        structured_llm = llm.with_structured_output(ConfluenceSearchIntent)
        intent: ConfluenceSearchIntent = await intent_prompt.pipe(structured_llm).ainvoke({"question": query})
        
        enhanced_logger.info(f"Generated Synonyms: {intent.technical_phrases + intent.related_concepts}")
        
        # --- STEP 2: Intelligent CQL Construction ---
        cql_parts = ["space = 'SUPPORT'", "type = 'page'"]
        
        # Build the Search Logic
        # Combine specific keywords and semantic synonyms into one list
        # all_phrases = intent.technical_phrases + intent.related_concepts
        
        # search_terms = []
        # for phrase in all_phrases:
        #     if " " in phrase:
        #         # It's a phrase, wrap in quotes for exact match
        #         search_terms.append(f'text ~ "{phrase}"')
        #         search_terms.append(f'title ~ "{phrase}"') # Boost title
        #     else:
        #         # It's a single specific word (like an ID), use wildcards
        #         search_terms.append(f'text ~ "{phrase}"')
        #         search_terms.append(f'title ~ "{phrase}*"')

        # # OR logic between the refined phrases
        # if search_terms:
        #     cql_parts.append(f"({' OR '.join(search_terms)})")
            
        # final_cql = " AND ".join(cql_parts)
        
        all_phrases = list(dict.fromkeys(intent.technical_phrases + intent.related_concepts))

        title_terms = []
        text_terms = []

        for phrase in all_phrases:
            phrase = phrase.strip()
            if not phrase:
                continue

            # Always quote phrases
            title_terms.append(f'title ~ "{phrase}"')
            text_terms.append(f'text ~ "{phrase}"')

        # Main query: phrase-based OR
        if title_terms or text_terms:
            cql_parts.append(f"(({ ' OR '.join(title_terms) }) OR ({ ' OR '.join(text_terms) }))")
    
        final_cql = " AND ".join(cql_parts)
        
        enhanced_logger.info(f"Generated CQL: {final_cql}")
        
        # --- STEP 3: Execution & Retrieval ---
        results = confluence_client.cql(final_cql, limit=10)
    
        if not results.get('results'):
            tokens = tokenize_for_title_search(intent.core_concept)
            # If core_concept is weak, fallback to user query tokens
            if len(tokens) < 2:
                tokens = tokenize_for_title_search(query)

            if tokens:
                token_terms = [f'title ~ "{t}"' for t in tokens[:6]]  # limit to avoid huge CQL
                fallback_cql = " AND ".join(["space = 'SUPPORT'", "type = 'page'"] + token_terms)

                enhanced_logger.info(f"Fallback token CQL: {fallback_cql}")
                results = confluence_client.cql(fallback_cql, limit=10)
                
        #FINAL no-results gate
        if not results.get("results"):
            return "I searched the support knowledge base but couldn't find relevant documents."

        
        # --- STEP 4: Content Processing (Fetch & Clean) ---
        print("Results", results)
        docs_content = []
        candidate_docs = []
        
        for page in results['results']:
            page_id = page['content']['id']
            title = page['content']['title']
            
            # Fetch storage format (HTML)
            body_data = confluence_client.get_page_by_id(page_id, expand='body.storage')
            raw_html = body_data['body']['storage']['value']
            
            # Clean HTML to plain text
            clean_text = clean_html(raw_html)
            
            # Structure for Re-ranker
            # The re-ranker specifically looks for the 'text' key
            candidate_docs.append({
                "text": clean_text,
                "title": title,
                "id": page_id,
                "source": results['_links'].get('base', '') + page['content']['_links'].get('webui', '')
            })
            
            # --- STEP 4.5: Re-ranking ---
        enhanced_logger.info("Starting Re-ranking process...")
        enhanced_logger.info(f"Re-ranking {len(candidate_docs)} candidates...")
        reranked_docs = await rerank_documents(query, candidate_docs, top_k=3)
        
        # If reranker returns empty
        if not reranked_docs:
            return "I searched the support knowledge base but couldn't find relevant documents."
        
        return reranked_docs
    
    except Exception as e:
        enhanced_logger.error(f"Confluence search API failed: {e}",exc_info=True)
        return None

def clean_html(html_content):
    """Helper to strip HTML tags and reduce token usage.
    
    1. Removes macros/boilerplate.
    2. Preserves headers and list structures.
    3. Returns more content (up to 3000 chars per doc).
    """
    
    if not html_content: return ""
    soup = BeautifulSoup(html_content, "html.parser")
    # get_text with separator ensures words don't merge (e.g. "header<br>text" -> "header text")
    # Remove standard Confluence junk (macros that don't render text well)
    for tag in soup(["script", "style", "ac:structured-macro"]):
        # Optional: Keep code blocks inside macros if needed, but usually they are messy
        tag.decompose()
        
    text = soup.get_text(separator=' ', strip=True)
    # Simple whitespace cleanup
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    clean_text = "\n".join(lines)
    # print("cleantext", clean_text[:5000])
    
    return clean_text[:4000] # Truncate to avoid context window overflow





