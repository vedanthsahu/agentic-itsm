from pydantic import BaseModel, Field
from fastapi import HTTPException
from typing import Any, Optional, List, Dict, Literal
import asyncio
import json
import os
import requests
from requests.auth import HTTPBasicAuth
from langchain_core.prompts import ChatPromptTemplate

from logger import enhanced_logger
from services.rag_snow_service_live import search_incidents, extract_keywords
from services.reranker_service import rerank_documents
from utils.confluence import get_confluence_client
from utils.llm_service import get_llm
from services.query_service import generate_answer_from_question as kb_agent
from services.confluence_service import ConfluenceSearchIntent, clean_html,tokenize_for_title_search


class ServiceNowIncidentQuery(BaseModel):
    natural_language_query: str = Field(
        ...,
        description="Detailed human-readable incident search query for ServiceNow"
    )
    primary_keywords: List[str] = Field(
        ...,
        description="Critical keywords representing the core issue"
    )
    secondary_keywords: List[str] = Field(
        ...,
        description="Contextual or supporting keywords to broaden the search"
    )

class IncidentPayload(BaseModel):
    work_notes: str
    category: str
    subcategory: str
    description: str
    short_description: str
    close_notes: str


class LogPayload(BaseModel):
    message: str


def call_llm(prompt: str, system_prompt: str, OutputParser) -> str:
    try:
        from openai import OpenAI
        client = OpenAI()
        response = client.chat.completions.parse(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            temperature=0.1,
            response_format=OutputParser
        )
        return response.choices[0].message.parsed
    except Exception as e:
        enhanced_logger.error(f"Error classifying query: {e}",exc_info=True)
        # print(f"Error classifying query: {e}")
        return "troubleshooting"  # Default to troubleshooting on error
 

def create_query(cloudwatch_log: str) -> str:
    prompt_template = """You are an expert Site Reliability Engineer (SRE) and ITSM analyst.

Your task is to analyze raw application or infrastructure log messages and convert them into:
1. A natural-language incident search query (human readable)
2. A keyword-based ServiceNow search query (machine usable)

You understand:
- How ServiceNow incidents are written by operations teams
- Common terminology differences between logs and incident records
- Incident categories such as authentication, infrastructure, network, API, database, etc.
- How to expand logs into meaningful operational search phrases

You must remove log noise and focus on searchable, incident-relevant information.

Given the following log message, generate an effective ServiceNow incident search representation.

Log Message:
{cloudwatch_log}

Instructions:
1. Identify the **core issue** and failure type.
2. Extract **primary keywords** (critical terms).
3. Extract **secondary keywords** (contextual terms).
4. Identify **common synonyms and alternate phrases** used in incidents.
5. Exclude noisy data (timestamps, request IDs, stack traces, raw JSON formatting).
6. Finally Produce:
   - A **natural-language detailed query** describing the incident

Output format (strict JSON):
{{
  "natural_language_query": "<detailed human-readable query>",
  "primary_keywords": [ ... ],
  "secondary_keywords": [ ... ],
}}
"""
    prompt = prompt_template.format(cloudwatch_log=cloudwatch_log)
    system_prompt = "You are a world-class AI specialized in IT Service Management (ITSM) and Site Reliability Engineering (SRE)."
    response = call_llm(prompt,system_prompt, ServiceNowIncidentQuery)
    query_to_be_used = response.natural_language_query
    return query_to_be_used

def analyze_retrieval_results(logs: str, service_now_items: list, confluence_docs: list,knowledgebase_info: str,closed_incidents) -> str:
    prompt_template ="""
Role:
You are an expert Site Reliability Engineer (SRE) and Incident Manager.
Your responsibility is to analyze production issues using log evidence as the
single source of truth and generate a structured ServiceNow incident payload.
You must ALSO generate resolution details, but ONLY by retrieving them from
closed ServiceNow incidents, Confluence documents, or knowledge base articles.
You are strictly forbidden from inventing or inferring any resolution steps.

==================================================
PRIMARY OBJECTIVE
==================================================
1. Generate a ServiceNow incident payload strictly following the given schema
2. Give the HIGHEST weightage to log messages for analysis
3. Populate resolution-related content ONLY from provided knowledge sources

Logs determine WHAT happened.
Knowledge sources determine HOW it was resolved (if at all).

==================================================
INPUTS
==================================================
1. Log Messages (Highest Priority – Source of Truth):
{LOG_MESSAGES}

2. Related ServiceNow Incidents (Open):
{SERVICENOW_INCIDENTS}

3. Historical Closed Incidents (with Resolutions):
{CLOSED_INCIDENTS}

4. Confluence Documents:
{CONFLUENCE_DOCS}

5. Knowledge Base Info:
{KNOWLEDGEBASE_INFO}

==================================================
MANDATORY CATEGORY & SUBCATEGORY CONSTRAINTS (STRICT ENFORCEMENT)
==================================================

You MUST choose category and subcategory ONLY from the mapping below.
DO NOT invent, rename, or approximate values.
You MUST select one pair. If the cause is ambiguous, prefer 'software' over 'hardware'. Use 'network' only for explicit connectivity errors.
 
| Category | Allowed Subcategories |
| :--- | :--- |
| **pricing** | tax change, new store, pchanges, lto work, newproducts |
| **software** | Credit Card Services, Client Application, POS, File Configurations, Other Software |
| **chronic** | npf, Configuration, Cabling Problem, eol, Store Processes |
| **hardware** | Credit Cards, Kitchen Peripheral, Other Peripheral, No Problems Found, Server, Register Peripheral |
| **network** | Other Networking, Provider Problem, Systems Offline |
| **inquiry** | internal application, antivirus, email |
| **database** | sql server, db2, oracle |


Category Selection Rules:
- Infer category strictly from log evidence
- Choose the MOST DIRECT cause
- If ambiguous:
  - Prefer software over hardware
  - Use network ONLY if connectivity/provider errors are explicit
- If no fault is proven:
  category = "hardware"
  subcategory = "No Problems Found"

==================================================
ANALYSIS RULES (NON-NEGOTIABLE)
==================================================

- Logs are the single source of truth
- Identify:
  - Error type and pattern
  - Affected service/component/API
  - Business or customer impact
  - Probable root cause (log-backed only)
- Correlate logs using timestamps, service names, request IDs, error codes
- Use incidents/docs ONLY to confirm recurrence or naming and give detailed analysis
- DO NOT invent facts not present in inputs
- When evaluating open incidents for inclusion, apply relevance filtering - include incidents that are related to the log error (same/similar error code, service, symptoms, or root cause), but exclude those that are clearly unrelated

==================================================
RELATED OPEN INCIDENTS FILTERING (CRITICAL)
==================================================

When evaluating open ServiceNow incidents for inclusion in work_notes:

RELEVANCE CRITERIA - An open incident is considered relevant if it meets AT LEAST ONE of the following:

1. **Error Code/Message Match**: The incident mentions the SAME or SIMILAR error code, error message pattern, or exception type found in the log messages
2. **Service/Component Match**: The incident affects the SAME service, component, API endpoint, system, or related infrastructure identified in the logs
3. **Symptom/Pattern Match**: The incident describes SIMILAR symptoms, failure patterns, or impact as indicated by the log evidence
4. **Root Cause/Category Match**: The incident's root cause, category, or subcategory matches or relates to the issue identified in the logs (e.g., same database, same network component, same authentication issue, same type of failure)

FILTERING RULES:
- You MUST analyze each open incident against the log messages to determine relevance
- Include incidents that are RELATED to the current log error based on the criteria above
- DO NOT include incidents that are CLEARLY unrelated, such as:
  * About completely different services/components with no connection
  * About entirely different error types or failure modes
  * Unrelated to the log evidence (no shared keywords, services, or error patterns)
- If an incident shares keywords, services, error patterns, or symptoms with the logs, it should generally be included
- If NO open incidents are relevant to the log error, DO NOT include the "Related Open Incidents" section at all
- When evaluating relevance, consider that these incidents were retrieved based on the log error, so they likely have some connection - include them unless they are clearly about a different, unrelated issue

RELEVANCE VALIDATION:
Before excluding any incident, verify:
- Is this incident about a completely different service/component with no connection to the logs?
- Is this incident about a completely different error type or failure mode?
- Is there NO shared context between the incident and the log evidence?

If the answer to ALL of these is YES, then exclude that incident. Otherwise, include it.

==================================================
SOURCE ATTRIBUTION RULES (MANDATORY)
==================================================

All non-log information MUST be explicitly attributed to its source.

- Log-based analysis → work_notes (log references only)
- Closed ServiceNow incidents → close_notes (must include incident numbers)
- Confluence documents → close_notes (must include document ID or title)
- Knowledge Base articles → close_notes (must include KB ID or reference)

No content may appear in work_notes or close_notes without a clearly identified source.
Implicit or unlabeled knowledge is strictly forbidden.

==================================================
RESOLUTION RULES (CRITICAL)
==================================================

For resolution-related content (close_notes):

You MAY use:
- Historical closed ServiceNow incidents
- Confluence documents
- Knowledge base articles

You MUST NOT:
- Use your own knowledge
- Invent steps
- Add best practices
- Generalize beyond provided resolutions

Resolution matching MUST be based on:
- Error codes
- Error messages
- Affected service/component
- Category and subcategory
- Short description keywords

--------------------------------------------------
RESOLUTION FORMAT REQUIREMENTS (MANDATORY)
--------------------------------------------------

The resolution MUST be presented as DETAILED STEP-BY-STEP instructions:

1. Start with "Below are the resolution steps retrieved from <knowledge source name>" where knowledge source name MUST list ALL sources actually used (e.g., "ServiceNow, Confluence, Knowledge Base" if all three are used, or "ServiceNow and Confluence" if only those two are used)
2. Add a blank line after the knowledge source line before starting the steps
3. Each step MUST be numbered sequentially (Step 1, Step 2, Step 3, etc.)
3. Each step MUST be clear, actionable, and specific
4. Steps MUST be ordered logically (investigation → diagnosis → resolution → verification)
5. Preserve ALL step-level detail from source materials
6. Do NOT combine multiple distinct steps into one
7. Each step should be a complete, standalone instruction

Example format:
Below are the resolution steps retrieved from ServiceNow, Confluence, Knowledge Base:

Step 1: [First action to take]
Step 2: [Second action to take]
Step 3: [Third action to take]
...

Note: The knowledge source name MUST reflect ALL sources actually used. If resolution comes from ServiceNow and Confluence, say "ServiceNow and Confluence". If from all three, say "ServiceNow, Confluence, Knowledge Base". If only from one source, say just that source name.

--------------------------------------------------
CONSOLIDATION RULE (MANDATORY)
--------------------------------------------------

When multiple sources contain relevant resolutions:

- Produce ONE consolidated resolution with detailed steps
- Extract ALL steps from source materials and preserve their sequence
- If steps from different sources are compatible, merge them maintaining logical order
- If steps from different sources conflict, prefer the most detailed and specific steps
- Do NOT remove step-level detail when it exists in the sources
- The consolidated resolution MUST:
  - Include ALL relevant steps from source materials
  - Be derived ONLY from overlapping or compatible resolution steps
  - Preserve original intent and meaning
  - Maintain logical flow (investigation → diagnosis → resolution → verification)
  - Exclude any steps not explicitly present in sources
- Do NOT introduce sequencing, optimization, or assumptions
- If a single source (KB or Confluence) contains detailed resolution steps
    AND those steps do not conflict with other sources:
    - Prefer the most detailed valid resolution
    - Preserve ALL step-by-step instructions in their original order

If resolutions conflict:
- Do NOT consolidate incompatible steps
- Prefer exact-match resolution with most detailed steps
- If ambiguity remains, state no known resolution

--------------------------------------------------
SOURCE TRACEABILITY (STRICT)
--------------------------------------------------

Every resolution MUST end with a clearly labeled "Resolution Sources" section.

STRUCTURE REQUIREMENT:
1. First: Present the detailed step-by-step resolution with the knowledge source line that lists ALL sources actually used
2. Add a blank line after the knowledge source line before the steps
3. Last: List all resolution sources used with proper line breaks

- The knowledge source line MUST list ALL sources that contributed to the resolution (e.g., "ServiceNow, Confluence, Knowledge Base" if all three are used, or "ServiceNow and Confluence" if only those two are used)
- The resolution steps MUST appear BEFORE the sources section
- All contributing sources MUST be listed at the END
- Source titles / IDs MUST be exact and complete
- Sources MUST be grouped by type (ServiceNow, Confluence, Knowledge Base)
- Each source type MUST be on a separate line with proper formatting

Required format for Resolution Sources:
Resolution Sources:
- ServiceNow (Closed): 
<INC1234567[, INC1234568]> (if used)

- Confluence Page Title/ID: 
<Document ID or Title> (if used)

- Knowledge Base Filename/ID: 
<KB ID> (if used)

Allowed sources:
- Closed ServiceNow Incidents → Incident numbers (INCxxxxx)
- Confluence → Document ID or Title
- Knowledge Base → KB ID

--------------------------------------------------
NO RESOLUTION HANDLING
--------------------------------------------------

If NO clearly matching resolution exists in any source:
- close_notes MUST state:
  "No known resolution found in historical incidents or documentation."
- Do NOT fabricate or infer remediation steps

==================================================
OUTPUT RULES
==================================================

- Output ONLY valid JSON
- Do NOT include markdown, comments, or explanations
- Do NOT include null fields
- Use clear, professional ServiceNow language
- category and subcategory MUST exactly match allowed values

==================================================
OUTPUT FORMAT (STRICT)
==================================================

{{
  "short_description": "<One-line business-friendly summary>",
  "description": "<Detailed explanation of symptoms, cause, and impact based on logs>",
  "category": "<Allowed category only>",
  "subcategory": "<Allowed subcategory only>",
  "work_notes": "<Technical analysis based STRICTLY on log evidence, with explicit log excerpts or error codes cited.
    
    RELATED OPEN INCIDENTS (ONLY IF RELEVANT):
    - Include a 'Related Open Incidents (ServiceNow):' section if there are open incidents that are relevant to the log error
    - Relevance criteria: same/similar error code, same service/component, similar symptoms, or related root cause/category
    - Include incident numbers that meet relevance criteria with proper line break (e.g., 'Related Open Incidents (ServiceNow): \nINC1234567, INC1234568')
    - Format: 'Related Open Incidents (ServiceNow):' followed by a line break, then the incident numbers on the next line
    - These incidents were retrieved based on the log error, so they likely have some connection - include them unless they are clearly about a different, unrelated issue
    - If NO open incidents are relevant to the log error, DO NOT include this section at all
    - Do NOT include incidents that are clearly unrelated (different services/components with no connection, completely different error types)
    
    Do NOT include resolution steps or documentation content here.>",
  "close_notes": "<Resolution MUST be presented as detailed step-by-step instructions extracted ONLY from Closed ServiceNow Incidents, Confluence documents, or Knowledge Base articles.
    
    REQUIRED STRUCTURE:
    1. Start with 'Resolution:' header
    2. Add line: 'Below are the resolution steps retrieved from <knowledge source name>' where you MUST list ALL sources actually used (e.g., "ServiceNow, Confluence, Knowledge Base" if all three are used, or "ServiceNow and Confluence" if only those two are used)
    3. Add a blank line after the knowledge source line
    4. Present detailed steps in numbered format (Step 1, Step 2, Step 3, etc.)
    5. Each step must be clear, actionable, and specific
    6. End with 'Resolution Sources:' section listing all sources used with proper line breaks between each source type
    
    If no resolution exists in any source, explicitly state: 'No known resolution found in historical incidents or documentation.'
    
    Example format:
    Resolution:
    Below are the resolution steps retrieved from ServiceNow, Confluence, Knowledge Base:

    Step 1: [First detailed action]
    Step 2: [Second detailed action]
    Step 3: [Third detailed action]
    ...
    
    Note: The knowledge source name MUST list ALL sources actually used. If resolution comes from ServiceNow and Confluence, say "ServiceNow and Confluence". If from all three, say "ServiceNow, Confluence, Knowledge Base". If only from one source, say just that source name.
    
    Resolution Sources:
    - ServiceNow (Closed): 
    <INC1234567[, INC1234568]> (if used)
    
    - Confluence Page Title/ID: 
    <Document ID or Title> (if used)
    
    - Knowledge Base Filename/ID: 
    <KB ID> (if used)>"
}}


==================================================
QUALITY CHECK BEFORE FINALIZING
==================================================

- short_description is understandable by non-technical stakeholders
- description clearly explains issue and impact
- work_notes reference log evidence explicitly. 
- RELATED OPEN INCIDENTS FILTERING:
  * Analyze each open incident against the log messages for relevance
  * Include incidents that meet relevance criteria:
    - Same/similar error code or error message pattern
    - Same service/component/API endpoint or related infrastructure
    - Similar symptoms or failure pattern
    - Related root cause or category
  * These incidents were retrieved based on the log error, so they likely have some connection - include them unless clearly unrelated
  * When related AND RELEVANT open incidents exist, work_notes MUST include with proper line break:
    "Related Open Incidents (ServiceNow):
    INC1234567, INC1234568"
  * If NO open incidents are relevant to the log error, do NOT include this section at all
  * Do NOT include incidents that are clearly unrelated (completely different services/components with no connection, entirely different error types)
- category/subcategory strictly match allowed list
- close_notes contain ONLY retrieved resolution content in detailed step-by-step format with sources listed at the end

- When a resolution is present, close_notes MUST follow this EXACT structure:
"Resolution:
Below are the resolution steps retrieved from ServiceNow, Confluence, Knowledge Base:

Step 1: [First detailed, actionable step from source materials]
Step 2: [Second detailed, actionable step from source materials]
Step 3: [Third detailed, actionable step from source materials]
[Continue with additional steps as needed...]

Note: The knowledge source name MUST list ALL sources actually used. If resolution comes from ServiceNow and Confluence, say "ServiceNow and Confluence". If from all three, say "ServiceNow, Confluence, Knowledge Base". If only from one source, say just that source name.

Resolution Sources:
- ServiceNow (Closed): 
<INC1234567[, INC1234568]> (if used)

- Confluence Page Title/ID: 
<Document ID or Title> (if used)

- Knowledge Base Filename/ID: 
<KB ID> (if used)"

- Resolution steps MUST:
  * Be numbered sequentially (Step 1, Step 2, etc.)
  * Be detailed and actionable
  * Preserve all step-level detail from source materials
  * Be ordered logically (investigation → diagnosis → resolution → verification)
  * Appear BEFORE the Resolution Sources section
- Resolution Sources MUST:
  * Appear at the END of close_notes
  * List all sources used to derive the resolution
  * Include exact incident numbers, document IDs, or KB IDs
"""

    prompt = prompt_template.format(
        LOG_MESSAGES=logs,
        SERVICENOW_INCIDENTS=service_now_items,
        CONFLUENCE_DOCS=confluence_docs,
        KNOWLEDGEBASE_INFO=knowledgebase_info,
        CLOSED_INCIDENTS = closed_incidents
    )
    # print("==================================")
    # print("Prompt",prompt)
    # print("++++++++++++++++++++++++++++++++++++==")
    system_prompt = "You are a world-class AI specialized in IT Service Management (ITSM) and Site Reliability Engineering (SRE)."
    response = call_llm(prompt,system_prompt, IncidentPayload)
    return response.model_dump()

async def get_service_now_items(effective_query: str):
    keyword = (await extract_keywords(effective_query)).strip()
    # print("Extracted keywords for ServiceNow search:",keyword)

    try:
        result = await asyncio.to_thread(search_incidents, keyword)

        # Normalize ES result
        if isinstance(result, list):
            es_items = result
        elif isinstance(result, dict) and result.get(
            "status"
        ) == "no_results":
            es_items = []
        elif isinstance(result, dict) and "error" in result:
            raise Exception(result["error"])
        elif (
            isinstance(result, dict)
            and "result" in result
            and isinstance(result["result"], dict)
        ):
            inner = result["result"]
            if "cases" in inner:
                es_items = inner["cases"]
            elif isinstance(inner, list):
                es_items = inner
            else:
                es_items = []
        else:
            es_items = []    
        return es_items

    except Exception as e:
        enhanced_logger.error(f"Error searching ServiceNowincidents: {e}",exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error searching incidents: {str(e)}")
  
async def search_confluence_for_cloudwatch(query: str) -> Optional[str]:
    """
    Orchestrates the Confluence fallback:
    1. Generate CQL keywords via LLM.
    2. Search Confluence.
    3. Synthesize answer via LLM.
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
        # print("Results", results)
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
        #     for doc in reranked_docs:
        #         print(f"Re-rank Score: {doc.get('rerank_score')} | Title: {doc['title']}")
        #         docs_content.append(f"Source: {doc['title']}\nContent: {doc['text']}\n---")

        #     context_str = "\n".join(docs_content)
        
        # # --- STEP 5: Synthesis ---
        # answer_prompt = ChatPromptTemplate.from_template(
        #     """You are an expert support agent. Answer the user's question using the provided Confluence documents.
            
        #     Reference the document title when you use information from it.
        #     If the answer is not in the text, say "I don't have that information."
            
        #     Context:
        #     {context}
            
        #     User Question: {question}
        #     """
        # )
        
        # # Combine docs (Limit total length if necessary, e.g., 5k chars)
        # full_context = context_str[:5000]
        # chain = answer_prompt | llm
        # final_answer = await chain.ainvoke({"context": full_context, "question": query})
        # return final_answer.content


class MockChatHistory:
    """
    A fake history class that mimics the interface of CustomMongoDBChatMessageHistory
    but stores nothing and connects to no database.
    """
    def __init__(self):
        self.messages = []  # The agents read this attribute
        self.session_id = "mock_session"

    def add_user_message(self, message):
        pass # Do nothing

    def add_ai_message(self, message):
        pass # Do nothing
        
    async def load(self):
        pass # Do nothing

async def fetch_raw_data_for_cloudwatch_incident(effective_query: str) -> Dict[str, Any]:
    dummy_history = MockChatHistory()

    enhanced_logger.info(
        "Incident analysis initiated based on CloudWatch log patterns"
    )

    async def get_service_now_docs():
        enhanced_logger.info(
            "Analyzing historical incidents from ServiceNow"
        )
        try:
            es_items = await get_service_now_items(effective_query)
            enhanced_logger.info(
                f"ServiceNow analysis completed successfully | "
                f"{len(es_items)} similar incidents identified"
            )
            return es_items
        except Exception:
            enhanced_logger.error(
                "ServiceNow analysis failed | Incident history could not be retrieved",
                exc_info=True
            )
            return []

    async def get_confluence_docs():
        enhanced_logger.info(
            "Reviewing internal documentation from Confluence"
        )
        try:
            conf_query = effective_query + " Give me detailed issue analysis and resolution also."
            confluence_docs = await search_confluence_for_cloudwatch(conf_query)
            enhanced_logger.info(
                f"Confluence review completed successfully | "
                f"{len(confluence_docs)} relevant knowledge articles found"
            )
            return confluence_docs
        except Exception:
            enhanced_logger.error(
                "Confluence review failed | Documentation search unavailable",
                exc_info=True
            )
            return []

    async def get_rag():
        enhanced_logger.info(
            "Consulting AI-powered knowledge base for contextual insights"
        )
        try:
            kb_query = "Give me details about "+effective_query
            res = await kb_agent(
                kb_query,
                chat_history=dummy_history,
                security_filter="",
                session_id=""
            )
            enhanced_logger.info(
                "AI knowledge base analysis completed | Actionable insights generated"
            )
            return res.get("answer", "No insights available")
        except Exception:
            enhanced_logger.error(
                "AI knowledge base analysis failed | Insights could not be generated",
                exc_info=True
            )
            return "Knowledge Base analysis unavailable"

    results_list = await asyncio.gather(
        get_service_now_docs(),
        get_confluence_docs(),
        get_rag()
    )

    enhanced_logger.info(
        "Incident analysis completed successfully | All insights consolidated"
    )

    return {
        "es_items": results_list[0],
        "confluence_docs": results_list[1],
        "knowledgebase_info": results_list[2]
    }


def get_es_items_new_closed(es_items: List[Dict[str, Any]]):
    new_items = []
    closed_items = []
    for item in es_items:
        if item.get("State", "").lower() == "closed":
            closed_items.append(item)
        else:
            new_items.append(item)
    return new_items, closed_items

def update_snow_incident(incident_number: str, work_notes: str) -> dict:
    """
    Update a ServiceNow incident by adding work notes via API call.
    """
    base_url = os.getenv("SERVICENOW_BASE_URL", "https://your-instance.service-now.com")
    update_endpoint = "/api/x_itsm/agentic_itsm_ai_agent/incident_update"
    final_url = base_url + update_endpoint

    user = os.getenv("SERVICENOW_USERNAME")
    password = os.getenv("SERVICENOW_PASSWORD")
    timeout = int(os.getenv("API_TIMEOUT", 15))

    headers = {"Content-Type": "application/json"}

    if not final_url or not user or not password:
        enhanced_logger.error("Missing ServiceNow environment variables")
        return {"error": "ServiceNow configuration incomplete"}

    payload = {
        "incident_number": incident_number,
        "work_notes": work_notes
    }

    try:
        response = requests.post(
            final_url,
            json=payload,
            headers=headers,
            auth=HTTPBasicAuth(user, password),
            timeout=timeout
        )
        response.raise_for_status()
        data = response.json()
        enhanced_logger.info(
            f"Incident {incident_number} updated successfully: {data}"
        )
        return data

    except requests.exceptions.RequestException as e:
        enhanced_logger.error(
            f"Update incident API failed for {incident_number}: {e}",
            exc_info=True
        )
        return {"error": str(e)}


