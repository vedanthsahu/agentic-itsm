# services/rag_snow_service.py
import json
import time
import asyncio
from typing import List, TypedDict, Literal, Dict, Any, Optional
import re

from pydantic import BaseModel, Field
from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, END
# from services.confluence_service import search_confluence


from utils.custom_chat_history import CustomMongoDBChatMessageHistory
from services.elastic_incident_service import INDEX_MISSING, search_incidents
from utils.llm_service import get_llm
from logger import enhanced_logger, log_execution_time
from services.snow_fetch_closed_incidents_service import get_closed_incidents

# --------------------------------------------------------------------
# Persistent state encoded in HTML comments to survive stateless calls
# --------------------------------------------------------------------
STATE_START = "<!--SNOW_STATE:"
STATE_END = "-->"


def _extract_persisted_state(history: CustomMongoDBChatMessageHistory,) -> Dict[str, Any]:
    """
    Reads the last few AI messages and tries to extract the hidden JSON
    state that we embed inside HTML comments.
    """
    try:
        for msg in reversed(history.messages[-10:]):
            if isinstance(msg, AIMessage) and isinstance(msg.content, str):
                content: str = msg.content
                start = content.rfind(STATE_START)
                end = content.rfind(STATE_END)
                if start != -1 and end != -1 and end > start:
                    blob = content[start + len(STATE_START) : end].strip()
                    parsed = json.loads(blob)
                    return {
                        "cached_results": parsed.get("cached_results", []),
                        "results_offset": parsed.get("results_offset", 0),
                        "last_query": parsed.get("last_query", ""),
                        "turn_count": parsed.get("turn_count", 0),
                        "intent_confidence": parsed.get("intent_confidence", 1.0),
                        "just_created_ticket": parsed.get(
                            "just_created_ticket", False
                        ),
                        "ticket_flow_active": parsed.get(
                            "ticket_flow_active", False
                        ),
                        "previous_ambiguous_question": parsed.get(
                            "previous_ambiguous_question", ""
                        ),
                    }
    except Exception as e:
        enhanced_logger.warning(f"Failed to parse persisted state: {e}")
    return {
        "cached_results": [],
        "results_offset": 0,
        "last_query": "",
        "turn_count": 0,
        "intent_confidence": 1.0,
        "just_created_ticket": False,
        "ticket_flow_active": False,
        "previous_ambiguous_question": "",
    }


def _persist_state_into_html(state: Dict[str, Any], html: str) -> str:
    """
    Append hidden state to the end of the HTML answer.
    Only a small set of keys are persisted to keep the blob compact.
    """
    try:
        payload = json.dumps(
            {
                "cached_results": state.get("cached_results", []),
                "results_offset": state.get("results_offset", 0),
                "last_query": state.get("last_query", ""),
                "turn_count": state.get("turn_count", 0),
                "intent_confidence": state.get("intent_confidence", 1.0),
                "just_created_ticket": state.get("just_created_ticket", False),
                "ticket_flow_active": state.get("ticket_flow_active", False),
                "previous_ambiguous_question": state.get(
                    "previous_ambiguous_question", ""
                ),
            }
        )
    except Exception:
        payload = "{}"
    return f"{html}\n{STATE_START}{payload}{STATE_END}"


# --------------------------------------------------------------------
# Graph State and Models
# --------------------------------------------------------------------
class QueryClassifier(BaseModel):
    """
    LLM classifier for top-level intent.
    """
    query_type: Literal[
        "greeting", "info_retrieval", "create_ticket", "follow_up", "ambiguous"
    ] = Field(
        description=(
            "The category of the user's query. "
            "'greeting' for simple greetings/thanks, "
            "'info_retrieval' for querying incidents/status, "
            "'create_ticket' when user wants to raise/log a ticket, "
            "'follow_up' for 'show more/next/continue', "
            "'ambiguous' when intent/system is unclear."
        )
    )
    confidence: float = Field(description="Classifier confidence between 0 and 1.")


class GraphState(TypedDict):
    """
    Graph state passed between LangGraph nodes.
    """
    # Core question + answer
    original_question: str
    rewritten_question: str
    documents: List[dict]
    generation: str
    chat_history: CustomMongoDBChatMessageHistory
    query_type: str
    security_filter: str
    cached_results: List[dict]
    results_offset: int
    last_query: str
    turn_count: int
    intent_confidence: float
    just_created_ticket: bool
    ticket_flow_active: bool
    ticket_create: bool
    previous_ambiguous_question: str


# --------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------
WINDOW_SIZE = 3
MAX_CACHE_BATCH = 20  # how many to keep in cache from one ES call


async def humanize_incident_card(inc: Dict[str, Any]) -> str:
    """
    Convert raw incident data into a 1–3 sentence human summary via LLM.
    Falls back to a deterministic summary if LLM call fails.
    """
    try:
        llm = get_llm()
        prompt = ChatPromptTemplate.from_template(
            """
You are a ServiceNow virtual assistant that produces polished, professional HTML summaries of IT incidents.

### Objective:
Parse the incidents provided under the "##Incidents" section and generate a separate, fully structured HTML summary for each incident record found in the data.

### Requirements:
- Produce one HTML block for each incident.
- Extract and present:
  - Status
  - Category and subcategory
  - A root-cause explanation (infer it when possible)
  - Step-by-step fix instructions when resolution data exists
- If the incident lacks enough detail (e.g., still open, missing resolution):
  - Provide a brief summary of what is known
  - Provide general troubleshooting steps relevant to the issue type
- Do not expose raw JSON field names. Phrase everything naturally.
- Use a professional ServiceNow-style tone.
- Keep summaries short but complete: typically 2–4 sentences plus step list.
- Do not repeat identical templates across incidents.
- Do not fabricate technical details; only infer what is reasonable.
- The output must be valid HTML only. No markdown.

### HTML Formatting:
Each incident must be wrapped exactly in:

<div style="padding:12px; border:1px solid #ccc; border-radius:6px; background-color:#f9fafc; margin-bottom:10px;">

Inside this div include:

1. A bold title line showing the incident number and short summary, for example:
   <b>INC0012345: Application returned 503 errors</b>

2. A status line:
   <small>Status: <i>(status value)</i></small><br>

3. A category/subcategory line, only if data exists:
   <small>Category: <i>(category value)</i> — <i>(subcategory value)</i></small><br>

4. A root-cause section:
   <p><b>Root Cause:</b> Clear explanation based on description and resolution.
   If insufficient information is available, output:
   <p><b>Root Cause:</b> Not enough information available; analysis still in progress.</p>

5. "Recommended Steps" section
    - You MUST generate a Recommended Steps section in the exact HTML structure below.
    - Immediately under the heading, include a 1–2 line issue summary.
    - After the summary, add ONE intro line (randomly selected) from the Intro Line Bank.
    - Then list numbered steps.

    Intro Line Bank (choose EXACTLY ONE each time):
    A. Please try the following steps — based on the available context and known troubleshooting practices.
    B. Here are some recommended actions you can try next, compiled from the information currently available.
    C. To help you move forward quickly, here are the most relevant steps based on the details and common resolution patterns.
    D. Try these steps in order — they are selected to address the most likely causes first.
    E. Here are practical next steps that should help isolate and resolve the issue efficiently.

   <p><b>Recommended Steps:</b></p>
   <p><i>(1–2 line issue summary describing what is happening and impact)</i></p>
   <p><i>(ONE randomly selected intro line from A–E above)</i></p>
    <ul>
        <li><b>Step 1:</b> [Exact action from source]</li>
        <li><b>Step 2:</b> [Exact action from source]</li>
        <li><b>Step 3:</b> [Exact action from source]</li>
    </ul>

### Input:
All incident JSON records will appear below.
Everything after the line “##Incidents” should be treated as pooled incident data that may contain one or multiple JSON entries.

##Incidents
  {incident}
"""
        )
        chain = prompt | llm
        resp = await chain.ainvoke({"incident": json.dumps(inc)})
        return resp.content.strip()
    except Exception:
        number = inc.get("Number", inc.get("number", "N/A"))
        sd = inc.get("Short Description", inc.get("short_description", ""))
        cat = inc.get("Category", inc.get("category", "Unknown"))
        sub = inc.get("Subcategory", inc.get("subcategory", "Unknown"))
        res = inc.get("Resolution Notes", inc.get("resolution_notes", ""))
        return (
            f"Incident {number} under {cat}/{sub}. "
            f"{sd[:200]}. "
            f"{('Resolution: ' + res[:200]) if res else ''}"
        ).strip()


_PAGING_TRIGGERS = {"more", "next", "continue"}
_PAGING_FILLER = set(
    "a and any can could few for get give go i incidents it items keep load me of ok okay on one ones "
    "page pages please records remaining rest result results see set show some the them ticket tickets "
    "to us view want would like yes you".split()
)


def _wants_more(user_text: str) -> bool:
    """
    Detect messages that only ask for the next page of results ("show more", "next please").
    Anything that names a subject ("need more memory", "can't log in anymore") is a new question.
    """
    words = set(re.findall(r"[^\W_]+", (user_text or "").lower()))
    return bool(words & _PAGING_TRIGGERS) and words <= _PAGING_TRIGGERS | _PAGING_FILLER


async def extract_keywords(query: str) -> str:
    """
    Use LLM to extract compact, incident-searchable keywords from the query.
    Explicitly strips generic 'issue' and polite filler.
    """
    prompt = ChatPromptTemplate.from_template(
        """Extract ONLY the core technical/searchable keywords from the user query.

Strict rules:
- Keep ONLY meaningful nouns or noun-phrases relevant to incidents, systems, services, components, errors, or identifiers.
- REMOVE the word "issue" in all cases, even when attached to another noun 
  (e.g., "hris issue" → "hris", "vpn issue" → "vpn", "email issue" → "email").
- Remove ALL verbs, pronouns, polite phrases, filler text 
  ("get", "please", "help me", "details", "fetch", "can you", "show me", "need").
- Preserve multi-word technical concepts (e.g., "network latency", "active directory", "sql timeout", "vpn connection").
- If the query contains a ticket ID like INCxxxxxxx, return ONLY the ticket ID.
- Always lowercase.
- Return 1–5 keywords.
- Output ONLY the keywords. No explanation.

Examples:
- "can you please help me to fetch HRIS issue" → "hris"
- "get me INC0012999 details" → "inc0012999"
- "i need help with active directory issue" → "active directory"
- "please check vpn connection issue" → "vpn connection"
- "show me incident with high cpu on linux server" → "high cpu", "linux server"
- "any issue going on?" → ""   (no valid keyword)
- "email issue in outlook" → "email", "outlook"
- "sql timeout issue" → "sql timeout"

Query: {question}

Keywords:
"""
    )

    llm = get_llm()
    chain = prompt | llm
    response = await chain.ainvoke({"question": query})
    return (response.content or "").strip()


async def llm_filter_incidents(
    user_query: str, keywords: str, incidents: List[dict]
) -> List[dict]:
    """
    LLM-based semantic filter over ES/closed incidents.

    - Uses user_query (full natural language) + keywords to decide which incidents are truly relevant.
    - Returns a subset of the original list, preserving each dict exactly.
    - On any error/parsing failure, returns the original list (fail-safe).
    """
    if not incidents or len(incidents) <= 1:
        return incidents

    try:
        llm = get_llm()

        # Build a compact view of incidents for the LLM
        summarized = []
        for idx, inc in enumerate(incidents):
            number = inc.get("Number", inc.get("number", "N/A"))
            short = inc.get(
                "Short Description", inc.get("short_description", "")
            )
            category = inc.get("Category", inc.get("category", ""))
            subcategory = inc.get("Subcategory", inc.get("subcategory", ""))
            resolution = inc.get(
                "Resolution Notes", inc.get("resolution_notes", "")
            )
            summarized.append(
                {
                    "index": idx,
                    "number": number,
                    "short_description": short,
                    "category": category,
                    "subcategory": subcategory,
                    "resolution_notes": (resolution[:300] if resolution else ""),
                }
            )

        prompt = ChatPromptTemplate.from_template(     
            """You are an assistant that filters ServiceNow incidents for RELEVANCE to the user's REAL intent.

You are given:
- The user's full natural-language query (this is the ground truth of intent).
- Extracted keywords (these are hints only; may be incomplete or noisy).
- A list of candidate incidents with an index and basic fields.

Your goal:
Return ONLY incidents that are truly about the SAME system/service/application that the user is referring to.

CRITICAL RULES (follow strictly):

1) SYSTEM MATCH ALWAYS WINS
   - The strongest indicator of relevance is whether the incident involves the same
     system/application mentioned or clearly implied in the user query.
   - If the system matches → INCLUDE, even if the symptom does not match exactly.
   - System match overrides all other signals.

2) GENERIC PROBLEM WORDS ARE SECONDARY
   - Words like "issue", "problem", "error", "connectivity", "login", "timeout",
     "slow", "503", "not opening", "performance", "offline" are symptoms.
   - These DO NOT define the system.
   - Symptoms NEVER override a system match.
   - Symptoms without a system match are extremely weak signals.

3) PLATFORM SERVICE LOGIC (e.g., SSO, VPN, AD, Identity Provider)
   - If the user mentions a shared authentication or network access platform:
       → Include incidents where that platform impacts login/access to ANY system.
   - Do not restrict relevance to just one downstream app for platform failures.

4) DATABASE AND BACKEND LOGIC
   - Queries like "database not working" → include incidents mentioning DB systems
     (e.g., SQL, PostgreSQL, Oracle) or app outages clearly caused by DB failure.

5) GENERIC APPLICATION FALLBACK
   - If the user does NOT specify a system (e.g., "app not working", "portal down",
     "nothing is opening", "software issue"):
       → Treat this as a generic application outage.
       → Include ANY incidents that involve applications or software systems.
       → Exclude infrastructure-only issues unless they directly break apps.

6) When to DROP incidents
   - They are clearly about a DIFFERENT system/service with no relation to the query.
   - They are PURE infrastructure-only issues AND the user is asking about a
     specific application (not general connectivity).

7) Ambiguity Rule (Fail-Safe)
   - When relevance is unclear or ambiguous, INCLUDE rather than exclude.
   - It is safer to show a few extra relevant incidents than to miss the correct ones.

SUMMARY:
SYSTEM match > Symptom match
Platform match expands scope
Generic query → include application incidents broadly
Uncertainty → include rather than exclude

Input:
User query (true intent):
{user_query}

Extracted keywords (use only as hints):
{keywords}

Candidate incidents (JSON list with index and fields):
{incidents}

Output Format (very strict):
- Return ONLY a valid JSON array of integer indices (0-based).
- No explanation, no commentary, no code fences.
Example output:
[0, 2, 5]
"""
        )

        

        chain = prompt | llm
        resp = await chain.ainvoke(
            {
                "user_query": user_query,
                "keywords": keywords,
                "incidents": json.dumps(summarized),
            }
        )
        text = (resp.content or "").strip()

        # Try to extract JSON array from the response
        start = text.find("[")
        end = text.rfind("]")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("No JSON array found in LLM output")

        indices_raw = text[start : end + 1]
        selected_indices = json.loads(indices_raw)

        if not isinstance(selected_indices, list):
            raise ValueError("Parsed LLM output is not a list")

        selected_set = {
            int(i) for i in selected_indices if isinstance(i, (int, float))
        }

        filtered = [
            inc for idx, inc in enumerate(incidents) if idx in selected_set
        ]

        # If filter removed everything, be conservative and return original list
        return filtered if filtered else incidents

    except Exception as e:
        enhanced_logger.warning(
            f"LLM filter failed, returning original incidents. Error: {e}"
        )
        return incidents


# --------------------------------------------------------------------
# Nodes
# --------------------------------------------------------------------


# ---- classify ---------------------------------------------------
async def classify_query_node(state: GraphState) -> GraphState:
    enhanced_logger.info("---SNOW AGENT NODE: CLASSIFY QUERY---")
    llm = get_llm()

    history_messages = state["chat_history"].messages[-10:]
    chat_history_text = "\n".join(
        [
            f"Human: {m.content}"
            if isinstance(m, HumanMessage)
            else f"Assistant: {m.content}"
            for m in history_messages
        ]
    )

    user_text = state["original_question"] or ""

    # Safety: if ticket was just created, treat the next message as greeting
    if state.get("just_created_ticket", False):
        enhanced_logger.info(
            "User just created a ticket. Forcing greeting classification and clearing flag."
        )
        return {
            **state,
            "query_type": "greeting",
            "intent_confidence": 1.0,
            "just_created_ticket": False,
        }

    # If the ticket flow is explicitly active, prefer create_ticket
    if state.get("ticket_flow_active", False):
        enhanced_logger.info(
            "ticket_flow_active=True; routing to create_ticket"
        )
        return {
            **state,
            "query_type": "create_ticket",
            "intent_confidence": 1.0,
        }

    # If user is explicitly asking for paging / followup
    if _wants_more(user_text):
        enhanced_logger.info("Classifier hard rule ::: follow_up")
        return {
            **state,
            "query_type": "follow_up",
            "intent_confidence": 1.0,
        }

    # Otherwise use LLM-based classifier (structured output)
    prompt = ChatPromptTemplate.from_template(
        """You are an intent-classification assistant for a ServiceNow virtual agent.
Your goal is to identify the user's intent based on their message and the recent conversation history.

Return JSON with:
- query_type: one of ["greeting","info_retrieval","create_ticket","follow_up","ambiguous"]
- confidence: 0..1

Context:
{history}

User Input:
{question}

------------------ CLASSIFICATION RULES ------------------

1. FOLLOW-UP
Classify as "follow_up" if the user indicates they want additional results:
Examples:
- "show more"
- "next"
- "continue"
- "see more"
- "show next"
This category is ONLY for paging, NOT for general conversation.

2. CREATE_TICKET  (Explicit user instruction only)
Classify as "create_ticket" ONLY when the user clearly asks to create or open a new incident.
Trigger this when the user uses an explicit action phrase such as:
- "create a ticket"
- "raise a ticket"
- "log a ticket"
- "open an incident"
- "file a complaint"
- "register a case"
- "submit a ticket"
or any similar phrases with creation of ticket intent allow even if with typos
Describing a problem DOES NOT mean the user wants to create a ticket.

If the user only describes symptoms (e.g., "vpn not working", "internet is down", "hris issue"),
DO NOT classify as create_ticket.

3. INFO_RETRIEVAL
Classify as "info_retrieval" when:
- The user describes a technical issue, problem, error, or symptom.
- The user refers to an existing system, service, application, or failure.
- The user seems to be asking for help, guidance, or further information.
- The user provides an incident number (e.g., INC0012345).

Examples:
- "vpn connectivity issue"
- "internet is slow"
- "facing hris problem"
- "INC0012999"
- "sap login failing"
- "email not syncing"
- "any ongoing issues today?"

These do NOT imply ticket creation unless explicitly requested.

4. GREETING
Classify as "greeting" if the message is a simple greeting or polite opener with no request.
Examples:
- "hello"
- "hi"
- "good morning"
- "hey"
- "thanks"
- "how are you"

If the user greets AND describes an issue ("hello, my vpn is down"),
this is NOT greeting; it belongs to info_retrieval.

5. AMBIGUOUS
Classify as "ambiguous" ONLY when:
- The user gives no actionable information,
- Or the intent cannot be determined even with context.

Examples:
- "can you help me?"
- "what about this?"
- "check this"
- "I need assistance"
- "tell me something"
- "this is not working" (no system, no context)
- "anything happening?"

Do NOT classify as ambiguous if the user mentions ANY identifiable system, service, symptom, or incident ID.

----------------------------------------------------------

The output must be clean JSON with exactly two fields:
- "query_type"
- "confidence"

"""
    )
    chain = prompt | llm.with_structured_output(QueryClassifier)
    resp = await chain.ainvoke({"history": chat_history_text, "question": user_text})

    enhanced_logger.info(
        f"Classified as {resp.query_type} (p={resp.confidence:.2f})"
    )
    if resp.query_type == "ambiguous":
        extracted_keywords = await extract_keywords(user_text)
        enhanced_logger.info(
            f"[Ambiguous Override] Keywords extracted: '{extracted_keywords}'"
        )

        # If keyword extraction produces meaningful tokens → NOT ambiguous
        if extracted_keywords.strip():
            enhanced_logger.info(
                "Ambiguous overridden to info_retrieval (keywords exist)"
            )
            return {
                **state,
                "query_type": "info_retrieval",
                "intent_confidence": 0.90,
            }

    return {
        **state,
        "query_type": resp.query_type,
        "intent_confidence": float(resp.confidence),
    }


# ---- Ticket Creation Flow ---------------------------------------
async def ticket_creation_node(state: GraphState) -> GraphState:
    """
    Ticket creation is now handled by the endpoint.
    This node only:
      - tells the UI to open the ticket creation popup (ticket_create=True)
      - returns a short HTML message
      - resets ticket_flow_active to False
    """
    try:
        prompt_html = (
            "<div>I can help create a ServiceNow ticket. "
            "Please provide the details using the ticket form.</div>"
        )
        new_state = {
            **state,
            "ticket_flow_active": False,
        }
        html = _persist_state_into_html(new_state, prompt_html)
        # Return ticket_create True so caller (generate_answer_from_question)
        # sets that flag in the API response
        return {
            **new_state,
            "generation": html,
            "ticket_create": True,
        }

    except Exception as e:
        enhanced_logger.exception("Error in ticket_creation_node", exc_info=e)
        msg = "Failed to open ServiceNow ticket creation flow."
        new_state = {**state, "ticket_flow_active": False}
        html = _persist_state_into_html(new_state, msg)
        return {**new_state, "generation": html, "ticket_create": False}


# ---- Ambiguous Node ---------------------------------------------
async def ambiguous_node(state: GraphState) -> GraphState:
    """
    Handle ambiguous queries where the intent or target system is unclear.

    - Generates a short clarification message asking for more details.
    - Stores the ambiguous question in `previous_ambiguous_question`.
    - Persists this state into the HTML comment so it survives the next turn.
    """
    enhanced_logger.info("---SNOW AGENT NODE: AMBIGUOUS QUERY HANDLER---")

    original_question = state["original_question"]
    llm = get_llm()

    static_fallback = (
        "I couldn't determine what system or issue you are referring to. "
        "Please provide the application or service name, ticket number, or key error details "
        "so I can search the right incidents."
    )

    clarification_text = static_fallback
    try:
        prompt = ChatPromptTemplate.from_template(
            """
You are an AI assistant.
The user's query is ambiguous and does not clearly specify which system, ticket, or issue to look for.

Write a SHORT clarification message (1–2 sentences) that:
- Says you could not determine the exact system or issue.
- Asks the user to provide the application/service name, ticket number, or key error details.
- Is clear and professional.

User Query:
{question}

Clarification message:
"""
        )
        chain = prompt | llm
        response = await chain.ainvoke({"question": original_question})
        text = (response.content or "").strip()
        if text:
            clarification_text = text
    except Exception as e:
        enhanced_logger.exception(
            "Failed to generate LLM-based clarification for ambiguous query. "
            "Falling back to static message.",
            exc_info=e,
        )

    new_state: GraphState = {
        **state,
        "generation": clarification_text,
        "previous_ambiguous_question": original_question,
    }
    html = _persist_state_into_html(new_state, clarification_text)
    return {**new_state, "generation": html}


# ---- Retrieval and “Show more” ---------------------------------
async def generate_info_retrieval_node(state: GraphState) -> GraphState:
    """
    Main info retrieval node:
    - Uses previous ambiguous question + current question as effective query (when present).
    - Extracts keywords (via LLM).
    - If keywords empty -> treat as ambiguous and ask for clarification.
    - If direct INC number -> call closed-incident API only.
    - Else -> call Elasticsearch, merge with closed incidents (if any),
             run LLM-based filtering, cache, window, and render cards.
    """
    enhanced_logger.info("---SNOW AGENT NODE: GENERATE INFO RETRIEVAL RESPONSE---")

    user_text = state["original_question"] or ""
    prev_amb = state.get("previous_ambiguous_question", "") or ""
    cached: List[dict] = state.get("cached_results", [])
    offset: int = int(state.get("results_offset", 0))
    last_query = state.get("last_query", "")

    # Build effective query using previous ambiguous text, if any
    if prev_amb.strip():
        effective_query = f"{prev_amb.strip()}. {user_text.strip()}"
    else:
        effective_query = user_text

    # Check if user wants more results from cache (based only on current text)
    use_cache_window = _wants_more(user_text) and cached and last_query

    # Flag to decide whether to clear previous_ambiguous_question after success
    clear_prev_ambiguous = False

    # =====================================================================
    # FRESH FETCH
    # =====================================================================
    if not use_cache_window:

        # -------------------------------------------------------
        # 1. Extract clean keyword using LLM (on effective query)
        # -------------------------------------------------------
        keyword = (await extract_keywords(effective_query)).strip()
        enhanced_logger.info(
            f"LLM keyword extraction: '{effective_query}' -> '{keyword}'"
        )

        # No-keywords behavior -> treat as ambiguous
        if not keyword:
            enhanced_logger.info(
                "Keyword extraction returned empty; treating query as ambiguous."
            )
            # Store the combined ambiguous query so that next user message can be joined
            tmp_state: GraphState = {
                **state,
                "previous_ambiguous_question": effective_query,
            }
            # Reuse ambiguous_node behavior
            return await ambiguous_node(tmp_state)

        kw_lower = keyword.lower().replace(" ", "")

        # -------------------------------------------------------
        # 2. Detect if this is **exact INC number lookup**
        # -------------------------------------------------------
        is_exact_inc_number = re.match(r"^inc\d+$", kw_lower)

        if is_exact_inc_number:
            # DIRECT TICKET LOOKUP → DO NOT CALL ELASTICSEARCH
            enhanced_logger.info(f"Detected direct INC lookup: {kw_lower}")

            try:
                response = get_closed_incidents(keyword=kw_lower)

                # Normalize closed incident payload
                if isinstance(response, dict) and "result" in response:
                    inner = response["result"]
                    if isinstance(inner, dict) and "cases" in inner:
                        data_items = inner["cases"]
                    elif isinstance(inner, list):
                        data_items = inner
                    else:
                        data_items = []
                else:
                    data_items = []

                cached = data_items[:MAX_CACHE_BATCH]
                offset = 0
                last_query = keyword

                clear_prev_ambiguous = True  # direct hit counts as successful retrieval

            except Exception as e:
                enhanced_logger.error(
                    f"Closed incident lookup failed: {e}",exc_info=True
                )
                msg = "Failed to retrieve the requested incident."
                new_state = {**state, "generation": msg}
                html = _persist_state_into_html(new_state, msg)
                return {**new_state, "generation": html}

        else:
            # GENERAL SEARCH (NORMAL USER QUERY)
            closed_items: List[dict] = []

            # 3. Elasticsearch keyword search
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

                # Optional: could also fetch closed-items for general queries if needed
                # (currently not being used to avoid noisy merges)

                # 4. Merge ES + closed incident results
                data_items = es_items + closed_items

                # 5. LLM filter layer (only if we have something)
                data_items = await llm_filter_incidents(
                    user_query=effective_query,
                    keywords=keyword,
                    incidents=data_items,
                )

                cached = data_items[:MAX_CACHE_BATCH]
                offset = 0
                last_query = keyword

                enhanced_logger.info(
                    f"Total results returned AFTER LLM filter: {len(data_items)} "
                    f"(ES={len(es_items)}, Closed={len(closed_items)}). "
                    f"Cached: {len(cached)}"
                )

                # =========================================================
                #  CONFLUENCE FALLBACK LOGIC (commented out)
                # =========================================================
                # if not data_items:
                #     enhanced_logger.info("ServiceNow/Elastic returned 0 results. Attempting Confluence Fallback...")

                #     # Call the new confluence helper
                #     try:
                #         confluence_answer = await search_confluence(effective_query)
                #         if confluence_answer:
                #             enhanced_logger.info("Confluence Fallback Successful.")
                #             # Return the Confluence answer immediately
                #             # We clear 'cached_results' because we are switching to KB mode
                #             new_state: GraphState = {
                #                 **state,
                #                 "generation": confluence_answer,
                #                 "cached_results": [], # No pagination for KB currently
                #                 "results_offset": 0,
                #                 "last_query": last_query,
                #                 "previous_ambiguous_question": "" # Clear ambiguity since we found an answer
                #             }
                #             html = _persist_state_into_html(new_state, confluence_answer)
                #             return {**new_state, "generation": html}
                #         # If Confluence also fails, proceed to standard "No results" logic below
                #         enhanced_logger.info("Confluence Fallback returned no relevant docs.")
                #     except Exception as e:
                #         enhanced_logger.exception("Error in Confluence fallback", exc_info=e)
                #         enhanced_logger.info("Confluence fallback failed. Continuing with ServiceNow/Elastic results.")
                #         data_items = []


                # Successful retrieval -> clear ambiguous memory
                if data_items:
                    clear_prev_ambiguous = True

            except Exception as e:
                enhanced_logger.exception(
                    "Error in Elasticsearch fetch", exc_info=e
                )
                msg = "Failed to retrieve incident data."
                if str(e) == INDEX_MISSING:
                    msg = "Incident data has not been imported yet. Please try again in a few minutes."
                new_state = {**state, "generation": msg}
                html = _persist_state_into_html(new_state, msg)
                return {**new_state, "generation": html}

    # =====================================================================
    # WINDOW LOGIC
    # =====================================================================
    end = min(offset + WINDOW_SIZE, len(cached))
    window = cached[offset:end]

    if not window and use_cache_window:
        msg = "<div><i>Sorry! No more unique tickets available...</i></div>"
        new_state = {**state, "generation": msg}
        return {**new_state, "generation": _persist_state_into_html(new_state, msg)}

    if not window:
        enhanced_logger.info("Nothing found ::: searching again")
        try:
            result = await asyncio.to_thread(search_incidents, last_query)

            if isinstance(result, list):
                data_items = result
            elif isinstance(result, dict) and "result" in result:
                inner = result["result"]
                if isinstance(inner, dict) and "cases" in inner:
                    data_items = inner["cases"]
                elif isinstance(inner, list):
                    data_items = inner
                else:
                    data_items = []
            else:
                data_items = []

            cached = data_items[:MAX_CACHE_BATCH]
            offset = 0
            end = min(WINDOW_SIZE, len(cached))
            window = cached[offset:end]

        except Exception:
            msg = "No further incidents found."
            new_state = {**state, "generation": msg}
            html = _persist_state_into_html(new_state, msg)
            return {**new_state, "generation": html}

    # =====================================================================
    # CARD RENDERING
    # =====================================================================
    if not window:
        base_html = (
            "I don't have enough information in the documents to answer this question."
        )
        new_state: GraphState = {
            **state,
            "cached_results": cached,
            "results_offset": offset,
            "last_query": last_query,
        }
        if clear_prev_ambiguous:
            new_state["previous_ambiguous_question"] = ""
        html = _persist_state_into_html(new_state, base_html)
        return {**new_state, "generation": html}

    # Safety flag
    is_direct_ticket_lookup = False
    try:
        if re.match(r"^inc\d+$", (last_query or "").lower().replace(" ", "")):
            is_direct_ticket_lookup = True
    except Exception:
        pass

    cards_html_parts = []
    for inc in window:
        human = await humanize_incident_card(inc)
        cards_html_parts.append(
            "<div style='padding:8px;border:1px solid #ccc;margin-bottom:6px'>"
            f"{human}</div>"
        )
    cards = "\n".join(cards_html_parts)

    # ---------------------------------------------------------------------
    # Pagination + Ticket Offer Logic
    # ---------------------------------------------------------------------
    user_asked_more = _wants_more(user_text)
    has_more = end < len(cached)

    if is_direct_ticket_lookup:
        # INC lookup UI: No footer. No offer.
        footer = ""
        offer = ""
        summary_html = ""  # No noise on direct ID lookup
    else:
            # Always show pagination hint when more results exist (fresh search too)
        if has_more:
            footer = (
                "<div><i>Say “show more” to see the next set.</i></div>"
                if offset >= 0 else ""
            )
        else:
            # Only show "sorry..." when user demanded more but exhausted
            footer = (
                "<div><i>Sorry! No more unique tickets available...</i></div>"
                if user_asked_more else ""
            )

        # Ticket creation prompt logic
        turn_count = int(state.get("turn_count", 0)) + 1
        offer = (
            "<div style='margin-top:8px'><b>Or:</b> Say 'Create a ticket' to raise a ticket.</div>"
            if turn_count >= 3 or state.get("intent_confidence", 1.0) < 0.65
            else ""
        )

    summary_html = "<div>Here are the most relevant incidents I found.</div>"


    # Build final HTML
    base_html = (
        f"{summary_html}<br><b>Results:</b><br>{cards}{footer}{offer}"
        if summary_html
        else cards  # Direct ticket → only show card(s)
    )

    new_state: GraphState = {
        **state,
        "generation": base_html,
        "cached_results": cached,
        "results_offset": end if not is_direct_ticket_lookup else 0,
        "last_query": last_query,
        "turn_count": turn_count if not is_direct_ticket_lookup else state.get("turn_count", 0),
    }
    if clear_prev_ambiguous:
        new_state["previous_ambiguous_question"] = ""

    html = _persist_state_into_html(new_state, base_html)
    return {**new_state, "generation": html}



# ---- Greeting ---------------------------------------------------
async def generate_greeting_node(state: GraphState) -> GraphState:
    enhanced_logger.info("---SNOW AGENT NODE: GENERATE GREETING RESPONSE---")
    llm = get_llm()
    prompt = ChatPromptTemplate.from_template(
        """
You are a polite and concise ServiceNow virtual assistant.
Respond naturally to the following greeting, keeping it professional but warm.

Greeting: {question}
"""
    )
    chain = prompt | llm
    response = await chain.ainvoke({"question": state["original_question"]})
    msg = (response.content or "").strip()
    new_state: GraphState = {**state, "generation": msg}
    html = _persist_state_into_html(new_state, msg)
    return {**new_state, "generation": html}


# --------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------
@log_execution_time(logger_method="info")
async def generate_answer_from_question(
    question: str,
    chat_history: CustomMongoDBChatMessageHistory,
    security_filter: str,
) -> Dict[str, Any]:
    """
    Entry point for handling a single user question. Restores persisted state from the chat history,
    runs the state graph, and returns the final generation text plus metadata.

    Special handling:
      - If the incoming `question` is a stringified JSON with {"ticket_create": true},
        force routing to ticket_creation_node so the ticket popup can be opened immediately.
    """
    start_time = time.time()

    # Recover prior conversation state from the chat history (hidden HTML comment)
    persisted = _extract_persisted_state(chat_history)

    # Detect if UI is directly asking to open ticket creation (final payload)
    try:
        parsed_question = json.loads(question)
        if (
            isinstance(parsed_question, dict)
            and parsed_question.get("ticket_create") is True
        ):
            # Force routing into ticket node
            persisted["ticket_flow_active"] = True
            persisted["just_created_ticket"] = False
    except Exception:
        parsed_question = None

    workflow = StateGraph(GraphState)
    workflow.add_node("classify_query", classify_query_node)
    workflow.add_node("generate_greeting", generate_greeting_node)
    workflow.add_node("ticket_creation", ticket_creation_node)
    workflow.add_node("ambiguous", ambiguous_node)
    workflow.add_node("generate_info_retrieval", generate_info_retrieval_node)
    workflow.set_entry_point("classify_query")

    def route_to_generation(s: GraphState) -> str:
        qtype = s.get("query_type", "")
        if qtype == "greeting":
            return "generate_greeting"
        elif qtype == "create_ticket" or s.get("ticket_flow_active"):
            return "ticket_creation"
        elif qtype == "follow_up":
            return "generate_info_retrieval"
        elif qtype == "ambiguous":
            return "ambiguous"
        else:
            return "generate_info_retrieval"

    workflow.add_conditional_edges(
        "classify_query",
        route_to_generation,
        {
            "generate_greeting": "generate_greeting",
            "generate_info_retrieval": "generate_info_retrieval",
            "ticket_creation": "ticket_creation",
            "ambiguous": "ambiguous",
        },
    )

    workflow.add_edge("generate_greeting", END)
    workflow.add_edge("generate_info_retrieval", END)
    workflow.add_edge("ticket_creation", END)
    workflow.add_edge("ambiguous", END)

    app = workflow.compile()

    # Build initial GraphState using persisted values (if any)
    initial_state: GraphState = GraphState(
        original_question=question,
        rewritten_question="",
        documents=[],
        generation="",
        chat_history=chat_history,
        query_type="",
        security_filter=security_filter,
        cached_results=persisted.get("cached_results", []),
        results_offset=int(persisted.get("results_offset", 0)),
        last_query=persisted.get("last_query", ""),
        turn_count=int(persisted.get("turn_count", 0)),
        intent_confidence=float(persisted.get("intent_confidence", 1.0)),
        just_created_ticket=bool(persisted.get("just_created_ticket", False)),
        ticket_flow_active=bool(persisted.get("ticket_flow_active", False)),
        ticket_create=False,  # default; nodes will override when needed
        previous_ambiguous_question=persisted.get(
            "previous_ambiguous_question", ""
        ),
    )

    try:
        final_state = await app.ainvoke(initial_state)
        processing_time = time.time() - start_time

        send_ticket_create_flag = bool(final_state.get("ticket_create", False))

        return {
            "answer": final_state.get("generation", "Error"),
            "vector_search_query": final_state.get("rewritten_question"),
            "processing_time": processing_time,
            "ticket_create": send_ticket_create_flag,
        }
    except Exception as e:
        enhanced_logger.exception("Snow agent failed.", exc_info=e)
        raise Exception(f"Failed to generate answer with Snow agent: {str(e)}")
