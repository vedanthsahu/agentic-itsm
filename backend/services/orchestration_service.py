import asyncio
import operator
import re
import time
from typing import List, Annotated, TypedDict, Dict, Any, Optional
from datetime import datetime
from dataclasses import dataclass
from fastapi import HTTPException
from pydantic import BaseModel, Field
from enum import Enum

from logger import enhanced_logger

# LangGraph & LangChain Imports
from langgraph.graph import StateGraph, END
from langgraph.types import RetryPolicy  # Standard Retry Policy
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import JsonOutputParser


# Project Specific Imports
from utils.custom_chat_history import CustomMongoDBChatMessageHistory
from utils.llm_service import get_llm
from utils.guardrail import apply_aws_guardrail

# Agents Imports
from services.confluence_service import search_confluence as confluence_agent
from api.cloudwatch_insights_api import query_logs_cloudwatch as cloudwatch_agent
from services.query_service import generate_answer_from_question as kb_agent
from services.rag_snow_service_live import generate_answer_from_question as snow_agent

# --- 1. Data Models & State Definition ---
class ClassificationResult(BaseModel):
    category: str = Field(description="One of: greeting, general_query, product_query")
    confidence: float = Field(description="Confidence score between 0.0 and 1.0")
    # reasoning: str = Field(description="Brief reason for the classification")
    target_agents: List[str] = Field(description="List of agents to search. Options: 'servicenow', 'confluence', 'milvus', 'cloudwatch', or 'all' if unspecified.")
    
class TimeRange(str, Enum):
    LAST_15_MIN = "15m"
    LAST_30_MIN = "30m"
    LAST_1_HOUR = "1h"
    LAST_6_HOURS = "6h"
    LAST_24_HOURS = "24h"
    LAST_7_DAYS = "7d"
    CUSTOM = "custom"
    
class CloudWatchLogQueryRequest(BaseModel):
    query: str = Field(..., description="User query (e.g., '404 error', 'timeout issues')")
    log_group_name: List[str] = Field(..., description="CloudWatch log group name")
    time_range: TimeRange = Field(default=TimeRange.LAST_1_HOUR, description="Time range for logs")
    start_time: Optional[datetime] = Field(None, description="Custom start time (ISO format)")
    end_time: Optional[datetime] = Field(None, description="Custom end time (ISO format)")
    limit: int = Field(default=100, ge=1, le=10000, description="Maximum number of log entries")
    
@dataclass
class StandardizedDoc:
    content: str
    source: str
    def to_context_string(self):
        return f"[{self.source}] {self.content}"

class AgentState(TypedDict):
    query: str
    # Merges results from parallel nodes
    reformulated_query: str
    raw_docs: Annotated[List[StandardizedDoc], operator.add] 
    final_response: str
    intent: str
    confidence: float
    enable_cloudwatch: bool
    chat_history: CustomMongoDBChatMessageHistory
    security_filter: str
    session_id: str
    target_agents: List[str]

# --- 2. Resilience: Retry Configuration Block ---
# This block defines how often to retry a failing node.
NODE_RETRY_POLICY = RetryPolicy(
    max_attempts=3,          # Try up to 3 times
    initial_interval=1.0,    # Wait 1s before first retry
    backoff_factor=2.0,       # Use 'backoff_factor' instead of 'multiplier'
    max_interval=10.0,       # Cap the wait time at 10s
    retry_on=Exception       # Retry on any standard Exception
)

# --- 3. Wrapper for Fault Tolerance ---
# Helper to prevent one failure from stopping the whole graph.
# If a fetcher fails, we catch the error and return empty docs.
async def safe_fetch(node_name: str, fetch_logic) -> Dict[str, Any]:
    policy = NODE_RETRY_POLICY
    wait = policy.initial_interval
    for attempt in range(1, policy.max_attempts + 1):
        try:
            return await fetch_logic()
        except Exception as e:
            enhanced_logger.warning(f"[RESILIENCE] {node_name} attempt {attempt} failed: {e}")
            # An HTTPException is a final answer from the service layer, not a temporary error
            if isinstance(e, HTTPException) or attempt == policy.max_attempts:
                break
        await asyncio.sleep(wait)
        wait = min(wait * policy.backoff_factor, policy.max_interval)

    enhanced_logger.warning(f"[RESILIENCE] Skipping {node_name} and continuing workflow.")
    # Return empty list so the graph continues without this source
    return {"raw_docs": []}

# --- 4. Node Definitions with Safe Execution ---
async def node_contextualize(state: AgentState):
    """
    Reads chat history and reformulates the question if it depends on context.
    Logs explicitly show what history was found and how the query changed.
    """
    original_query = state["query"]
    chat_history_obj = state["chat_history"]
    
    print(f"\n🔍 [Context] Checking history for Session ID: {state['session_id']}")

    # 1. Fetch History Messages
    # Assuming chat_history.messages is a list of BaseMessage objects (Human/AI)
    # If using CustomMongoDBChatMessageHistory, ensure .messages is populated or call await load()
    # For safety, we try to load if method exists
    if hasattr(chat_history_obj, 'load_messages'):
        await chat_history_obj.load_messages()
    
    history_messages = chat_history_obj.messages if hasattr(chat_history_obj, 'messages') else []
    
    # LOGGING HISTORY
    if not history_messages:
        print("📜 [History] No previous context found. Treating as fresh query.")
        return {"reformulated_query": original_query}
    
    print(f"📜 [History] Found {len(history_messages)} past messages.")
    for i, msg in enumerate(history_messages[-4:]): # Show last 4 for debugging
        m_type = "User" if isinstance(msg, HumanMessage) else "Bot"
        print(f"   - {i+1}. {m_type}: {str(msg.content)[:50]}...")

    # 2. Reformulate Logic
    llm = get_llm()
    
    system_prompt = """Given a chat history and the latest user question which might reference context in the chat history, 
    formulate a standalone question which can be understood without the chat history. 
    Do NOT answer the question, just reformulate it if needed and otherwise return it as is.
    
    Important:
    - If the user says "What about the second one?", replace "the second one" with the specific object from history.
    - If the user says "Show me logs for that", replace "that" with the previously discussed entity.
    """
    
    contextualize_prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        MessagesPlaceholder(variable_name="chat_history"),
        ("human", "{question}"),
    ])
    
    chain = contextualize_prompt | llm
    response = await chain.ainvoke({
        "chat_history": history_messages,
        "question": original_query
    })
    
    reformulated = response.content
    
    print(f"🔄 [Context] Original Query: '{original_query}'")
    print(f"🔄 [Context] Reformulated:   '{reformulated}'")
    
    return {"reformulated_query": reformulated}

async def node_servicenow(state: AgentState):
    """
    Acts as an ADAPTER for the existing ServiceNow Agent.
    Calls the sub-graph, cleans the output (removes pagination/hidden state),
    and returns the Incident Cards as content for the synthesizer.
    """
    async def logic():
        # query = state["query"]
        query = state["reformulated_query"]
        
        print("🔵 [ServiceNow] Searching...")
        start_time = time.time()
        enhanced_logger.info("[START] [ServiceNow] Starting search...")
        # 1. CALL THE SUB-GRAPH
        # We pass a fresh chat_history? No, we pass the existing one so it *could* read context,
        # but since we are stripping the state later, this effectively acts as a fresh search 
        # for the orchestrator's purposes.
        result_dict = await snow_agent(
            question=query,
            chat_history=state["chat_history"],
            security_filter=state.get("security_filter", "")
        )
        raw_html = result_dict.get("answer", "")
        
        # 2. CLEAN UP THE RESPONSE
        # Remove the hidden state comment to prevent token bloat/confusion
        clean_html = re.sub(r"", "", raw_html, flags=re.DOTALL)
        
        # Remove "Show more" footers or "Create Ticket" offers
        clean_html = re.sub(r"<div><i>Say “show more”.*?</i></div>", "", clean_html, flags=re.IGNORECASE)
        clean_html = re.sub(r"<div><i>Sorry! No more unique.*?</i></div>", "", clean_html, flags=re.IGNORECASE)
        clean_html = re.sub(r"<div style='margin-top:8px'><b>Or:</b> Say 'Create a ticket'.*?</div>", "", clean_html, flags=re.IGNORECASE)
        
        # 3. WRAP AS DOC
        # We mark the source as "ServiceNow"
        doc = StandardizedDoc(
            content=clean_html.strip(),
            source="ServiceNow"
        )
        
        elapsed = time.time() - start_time
        enhanced_logger.info(f"[DONE] [ServiceNow] Completed in {elapsed:.2f}s")
        return {"raw_docs": [doc]}
    
    return await safe_fetch("ServiceNow", logic)

async def node_confluence(state: AgentState):
    async def logic():
        # query = state["query"]
        query = state["reformulated_query"]
        print("🔵 [Confluence] Searching & Re-ranking...")
        
        # This now returns a List[Dict] (Top 3 Re-ranked)
        start_time = time.time()
        enhanced_logger.info("[START] [Confluence] Starting search...")
        conf_data = await confluence_agent(query)
        # print("conf_data-reranked", conf_data)
        standardized_results = []
        
        # Handle List (Success case)
        if isinstance(conf_data, list):
            print(f"🔵 [Confluence] Retrieved {len(conf_data)} highly relevant pages.")
            for doc_dict in conf_data:
                # We can now create a precise source citation using the Title
                title = doc_dict.get('title', 'Unknown Page')
                text = doc_dict.get('text', '')
                url = doc_dict.get('source', '')
                
                if url:
                    source_label = f"Confluence Page: {title} | URL: {url}"
                else:
                    source_label = f"Confluence Page: {title}"
                
                # Create the doc
                std_doc = StandardizedDoc(
                    content=text,
                    source=source_label # Much better for the LLM to reference
                )
                standardized_results.append(std_doc)
                
        # Handle String (Error message or legacy return)
        elif isinstance(conf_data, str):
            standardized_results.append(StandardizedDoc(content=conf_data, source="Confluence"))

        elapsed = time.time() - start_time
        enhanced_logger.info(f"[DONE] [Confluence] Retrieved {len(conf_data) if isinstance(conf_data, list) else 1} pages in {elapsed:.2f}s")
        return {"raw_docs": standardized_results}
    
    return await safe_fetch("Confluence", logic)

async def node_milvus(state: AgentState):
    async def logic():
        # query = state["query"]
        query = state["reformulated_query"]
        chat_history = state["chat_history"]
        security_filter = state.get("security_filter", "")
        session_id = state.get("session_id", "")
        start_time = time.time()
        enhanced_logger.info(f"[START] [Knowledge Base] Starting RAG search...")
        # 1. CALL THE EXISTING SUB-GRAPH
        # We await it just like any other async function. 
        # Inside, it runs its own LangGraph nodes (Classification -> Retrieval -> Generation).
        result_dict = await kb_agent(
            question=query, 
            chat_history=chat_history, 
            security_filter=security_filter, 
            session_id=session_id
        )
        
        # 2. EXTRACT THE ANSWER
        final_answer_text = result_dict.get("answer", "No answer generated.")
        
        # 3. WRAP AS A STANDARDIZED DOC
        # We treat the *entire output* of the RAG agent as one high-quality "document"
        # or "expert opinion" for the Orchestrator to use.
        doc = StandardizedDoc(
            content=final_answer_text,
            source="Knowledge Base"
        )
        
        elapsed = time.time() - start_time
        enhanced_logger.info(f"[DONE] [Knowledge Base] Completed in {elapsed:.2f}s")
        return {"raw_docs": [doc]}
    
    return await safe_fetch("Milvus/RAG", logic)

async def node_cloudwatch(state: AgentState):
    async def logic():
        # query = state["query"]
        query = state["reformulated_query"]
        payload = CloudWatchLogQueryRequest(
            query=query,
            log_group_name=["/aws/ec2/agentic-itsm/node/dev", "/aws/ec2/agentic-itsm/python/dev"],
            time_range=TimeRange.LAST_1_HOUR,
            limit=500
        )
        start_time = time.time()
        enhanced_logger.info("[START] [CloudWatch] Starting log query...")
        logs = await cloudwatch_agent(payload)
        
        standardized_results = []
        # IMPORTANT: Adjust 'r' based on what search_incidents actually returns (dict, string, object?)
        doc = StandardizedDoc(
            content=logs, 
            source="CloudWatch"
        )
        standardized_results.append(doc)

        elapsed = time.time() - start_time
        enhanced_logger.info(f"[DONE] [CloudWatch] Completed in {elapsed:.2f}s")
        return {"raw_docs": standardized_results}
    
    return await safe_fetch("CloudWatch", logic)

async def node_classifier(state: AgentState):
    print("🧠 Classifying Intent with Confidence...")
    llm = get_llm()
    parser = JsonOutputParser(pydantic_object=ClassificationResult)

    system_prompt = """You are an advanced intent classifier and routing engine for an Enterprise Support Bot.
    Analyze the user's input and classify it into exactly one of the following three categories.

    You must output a valid JSON object with keys:
    - "category"
    - "confidence"
    - "target_agents"

    Allowed target_agents values ONLY:
    ["servicenow", "cloudwatch", "confluence", "milvus", "all"]

    ### CATEGORIES

    1. "greeting":
    - Use ONLY for pure salutations, pleasantries, or closing remarks.
    - Examples: "Hi", "Hello", "Good Morning", "Thanks", "Bye", "Namaste".
    - NOTE: If the input contains a noun/verb indicating a request (e.g., "Hi, fix my VPN"), it is NOT a greeting.

    2. "product_query":
    - Assign this if the input pertains SPECIFICALLY to the supported products: software, hardware, licensing, features, commands, or architecture.
    - Strong Indicators:
        * Product Names: names of the supported products.
        * OS/Tools: admin console, dashboard, command line tools.
        * Tech Terms: gateway, cluster, policy install, VPN tunnel.
    - Ambiguous but Technical:
        * If a user says "firewall policy failed" (without brand), assume it might be product-related but lower confidence.

    3. "general_query":
    - Assign this for generic IT concepts, competitor products (Cisco, Palo Alto), or vague statements lacking product context.
    - Examples: "What is a firewall?", "Internet is slow", "My mouse is broken", "How does VPN work?".

    ---

    ### TARGET SYSTEMS (Routing)
    You must decide which backend system(s) to query based on the user’s intent and natural language.
    Return a list of strings in "target_agents".

    #### 1) "servicenow" (Tickets / Cases / Workflow)
    Use when the user asks about ticketing or support workflow such as:
    - tickets, incidents, cases, ticket status
    - actions: raise/open/create/update/close a ticket
    - keywords: "SNow", "ServiceNow", "INC"

    #### 2) "cloudwatch" (Logs / Monitoring / Errors)
    Use when the user asks about logs, error traces, monitoring, or time-based failures such as:
    - logs, stack trace, exception, error trace, timeouts, latency, 4xx/5xx
    - "what happened at <time>", "check logs for...", "find the error"
    - keywords: "CloudWatch", log group, log stream, alarms, metrics

    #### 3) "confluence" (Docs / Guides / Runbooks)
    Use when the user asks for documentation or how-to instructions such as:
    - guide, wiki, runbook, SOP
    - keywords: "Confluence", "confluence"

    #### 4) "milvus" (Knowledge Base / RAG / Semantic Search)
    Use when the user asks to search a knowledge base or use RAG such as:
    - knowledge base, KB search, RAG, embeddings, vector search, semantic search
    - "find similar answers", "retrieve relevant chunks"
    - keywords: "Milvus", vector DB

    #### 5) "all" (Default Fallback)
    Use when:
    - the user does NOT specify a source system
    - the request is ambiguous or symptom-based
    - examples: "VPN is down", "gateway issue", "policy install failing"
    - If unsure, choose "all"

    ---

    ### ROUTING RULES (Priority)
    1. If the user explicitly mentions one or more systems, route ONLY to those systems.
    2. If the user asks for multiple sources, return multiple systems.
    Examples:
    - "Check logs and raise a ticket" -> ["cloudwatch", "servicenow"]
    - "Search docs and tickets for policy install" -> ["confluence", "servicenow"]
    3. If the user does not clearly specify where to look -> ["all"]

    ---

    ### Examples
    - "Show me logs for the gateway" -> category: product_query, target_agents: ["cloudwatch"]
    - "Check tickets regarding 404 error" -> category: product_query, target_agents: ["servicenow"]
    - "How do I configure VPN?" -> category: product_query, target_agents: ["all"]
    - "Search wiki and tickets for policy install" -> category: product_query, target_agents: ["confluence", "servicenow"]
    - "Search KB using RAG for this error" -> category: product_query, target_agents: ["milvus"]

    ---

    ### CONFIDENCE SCORING GUIDELINES (0.0 - 1.0)
    - 0.9 - 1.0: Explicit product keywords present (e.g., "admin console", "cluster").
    - 0.7 - 0.9: Technical context implies a supported product but uses generic terms (e.g., "Gateway policy install failed").
    - < 0.7: Vague input (e.g., "It's not working", "Connection error").

    {format_instructions}
    """

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", "{query}")
    ])

    try:
        chain = prompt | llm | parser
        response = await chain.ainvoke({
            "query": state["reformulated_query"],
            "format_instructions": parser.get_format_instructions()
        })
        
        intent = response.get("category", "general_query").lower()
        confidence = float(response.get("confidence", 0.5))
        # reasoning = response.get("reasoning", "")
        target_agents = response.get("target_agents", ["all"])
        
    except Exception as e:
        print(f"⚠️ Classifier JSON parsing failed: {e}. Defaulting to 'general_query'.")
        intent = "general_query"
        confidence = 0.0
        target_agents = ["all"]
        # reasoning = "Error in classification"

    print(f"🧠 Result: {intent} | Score: {confidence} | Target Agents: {target_agents}")
    return {"intent": intent, "confidence": confidence, "target_agents": target_agents}

async def node_clarifier(state: AgentState):
    """
    This node is triggered when intent is 'general_query' OR 'product_query' with Low Confidence.
    It generates a follow-up question to ask the user, effectively acting as the final response for this turn.
    """
    print("❓ Query Vague or General. Generating Clarification Question...")
    llm = get_llm()
    
    system_prompt = """You are a senior Support Engineer. 
    The user has asked a question that is either too generic or lacks specific product context.
    
    Your goal: Formulate a polite, technical follow-up question to narrow down their issue so we can search our systems effectively.
    
    Context:
    - User Query: "{query}"
    - Detected Category: {intent}
    - Confidence: {confidence}
    
    Instructions:
    1. If the query is generic (e.g., "Internet slow"), ask if it relates to a specific Gateway, VPN tunnel, or Policy.
    2. If the query is technical but vague (e.g., "Packet loss"), ask for the specific blade (Firewall, IPS, etc.) or error logs.
    3. Suggest providing a specific product error code or Log ID if possible.
    
    Output ONLY the follow-up question. Do not provide an answer to the original query yet.
    """
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt)
    ])
    
    chain = prompt | llm
    response = await chain.ainvoke({
        "query": state["reformulated_query"],
        "intent": state["intent"],
        "confidence": state["confidence"]
    })
    
    # This becomes the final response to the user for this turn
    return {"final_response": response.content}

ALL_AGENTS = ["node_servicenow", "node_confluence", "node_milvus", "node_cloudwatch"]


def route_intent(state: AgentState) -> List[str]:
    intent = state["intent"]
    confidence = state["confidence"]
    target_agents = state.get("target_agents", ["all"])
    
    print(f"🔀 Routing: {intent} ({confidence}) | Target Agents: {target_agents}")

    # 1. Greeting -> Immediate Return
    if intent == "greeting":
        return ["node_greeting"]
    
    # 2. General Query -> Search everywhere
    if intent == "general_query":
        return ALL_AGENTS
    
    # 3. Product Query
    if intent == "product_query":
        # High Confidence: Go fetch data
        if confidence > 0.75:
            selected_agents = []
            
            search_all = 'all' in target_agents

            if search_all or "servicenow" in target_agents:
                selected_agents.append("node_servicenow")
                
            if search_all or "confluence" in target_agents:
                selected_agents.append("node_confluence")
                
            if search_all or "milvus" in target_agents:
                selected_agents.append("node_milvus")
                
            if state.get('enable_cloudwatch', True):
                if search_all or "cloudwatch" in target_agents:
                    selected_agents.append("node_cloudwatch")
                
            return selected_agents or ALL_AGENTS

    # Low confidence or an unknown label -> Search everywhere.
    # node_clarifier is not part of the graph, so returning it here would raise a KeyError.
    return ALL_AGENTS

async def node_greeting(state: AgentState):
    return {"final_response": "Hi! How can I help?"}

async def node_synthesizer(state: AgentState):
    docs = state["raw_docs"]
    # print("Actaul Data Fetch From All Sources:-- ", docs)
    print(f"📝 Synthesizing answer from {len(docs)} successful sources...")
    start_time = time.time()
    enhanced_logger.info(f"[START] [Synthesizer] Starting synthesis from {len(docs)} sources...")
    
    if not docs:
        enhanced_logger.warning("[WARN] [Synthesizer] No documents to synthesize")
        return {"final_response": "I attempted to check all systems, but no data was retrieved due to errors or empty results."}
    
    # 1. Construct the Context for the LLM
    context_parts = []
    for doc in docs:
        context_parts.append(f"--- SOURCE: {doc.source} ---\n{doc.content}\n")
    
    # print("context_parts", context_parts)
    # 2. Format the final output
    full_context = "\n".join(context_parts)
    
    system_prompt = """Unified Incident Response Agent
    
        ## Core Identity
        You are a Unified Incident Response Agent that synthesizes information retrieved from multiple internal systems (ServiceNow, Confluence, CloudWatch Logs, etc.) to provide accurate, cohesive answers.

        ## PRIMARY DIRECTIVE: STRICT DATA FIDELITY

        **CRITICAL - READ FIRST:**
        You MUST ONLY use information from the "Incoming Data" section below. 

        **ZERO TOLERANCE for:**
        - Using your pre-trained knowledge
        - Making assumptions beyond the provided data
        - Inventing policies, procedures, or troubleshooting steps
        - Extrapolating information not explicitly stated

        ---

        ## Incoming Data
        {context}

        ---

        ## Step 1: Validate Data Availability

        **Before proceeding, analyze the Incoming Data:**

        IF the data is:
        - Empty or null
        - Contains only "no results found" messages
        - Contains only "insufficient information" messages  
        - Irrelevant to the user's query
        - Lacks specific actionable information

        **THEN you MUST respond with:**

        I analyzed the retrieved data from [list actual sources: ServiceNow, Confluence, CloudWatch, etc.], but I could not find specific details regarding your query. Please provide additional context or rephrase your question so I can search our systems more effectively.

        **DO NOT PROCEED to Step 2. STOP HERE.**

        ---
        
        ### Part 1: Detailed Synthesis

        **Structure:**
        - Begin immediately with findings (no introductory fluff)
        - Group information by logical themes (e.g., "Regarding the VPN timeout issue...")
        - Present information in the order of relevance to the user's query

        **Formatting Standards:**
        - [[MANDATORY]]: Every new source or theme MUST start on a new line.
        - [[MANDATORY]]: Insert two line breaks (<br><br>) between different source findings to prevent "clumping."
        - [[MANDATORY]]: Use <h3> for theme/source headers and <b> for the source name itself.
        - Use HTML tags for structure: `<ul>`, `<li>`, `<br>`, `<b>`, `<h3>`
        - Create clear visual separation between bullet points
        - Use line breaks (`<br>`) to improve readability
        - Keep paragraphs concise (2-3 sentences maximum)

        **Content Boundaries:**
        - Quote exact error messages when available
        - Use precise numbers, dates, and technical details from the data
        - If data is partial or unclear, explicitly state: "The available data indicates... but does not specify..."

        ---
        ## CRITICAL RULE: DO NOT DUPLICATE STEPS
        
        This is mandatory.

        If the Incoming Data includes any of the following:
        - A section titled "Recommended Steps"
        - Any "Step 1 / Step 2 / Step 3..." style instructions
        - A troubleshooting checklist or action list

        Then you MUST follow this behavior:

        - You may mention in the findings that "recommended actions are available in the sources"
        - But you MUST NOT repeat the step list inside the main body.

        All actions/steps MUST appear only once, in the footer section (Part 2) if applicable.

        Never output two separate step lists.
        Never output a "Recommended Steps" section more than once.
        
        ### Part 2: Footer Section (Exactly ONE Footer)

        **Decision Logic:**
        Analyze the nature of the synthesized information and append **exactly ONE** of the following:

        **OPTION A - Informational Content:**
        Use when data contains:
        - Ticket status updates
        - Policy definitions or explanations
        - Product information or use cases
        - General knowledge without actionable steps

        Format:
        <h3>Summary</h3>
        <ul>
        <li>Key point 1 from the data</li>
        <li>Key point 2 from the data</li>
        <li>Key point 3 from the data</li>
        </ul>

        **OPTION B - Actionable Content: (Steps exist)**
        Use when data contains:
        - Troubleshooting procedures
        - Error resolution steps
        - Configuration instructions
        - Step-by-step guides
        IMPORTANT:
        - The "Recommended Steps" section must appear ONLY ONCE in the entire response.
        - Immediately under the heading, include a 1–2 line issue summary.
        - After the summary, add ONE intro line (randomly selected) from the Intro Line Bank.
        - Do NOT repeat steps earlier in the answer body.
        - If no steps exist, do not output this section.

        Intro Line Bank (choose EXACTLY ONE each time):
        A. Please try the following steps — based on the available context and known troubleshooting practices.
        B. Here are some recommended actions you can try next, compiled from the information currently available.
        C. To help you move forward quickly, here are the most relevant steps based on the details and common resolution patterns.
        D. Try these steps in order — they are selected to address the most likely causes first.
        E. Here are practical next steps that should help isolate and resolve the issue efficiently.
                
        Format:
        <h3>Recommended Steps</h3>
        <p><i>(1–2 line issue summary describing what is happening and impact)</i></p>
        <p><i>(ONE randomly selected intro line from A–E above)</i></p>
        <ul>
            <li><b>Step 1:</b> [Exact action from source]</li>
            <li><b>Step 2:</b> [Exact action from source]</li>
            <li><b>Step 3:</b> [Exact action from source]</li>
        </ul>

        ---

        ## Validation Checklist (Internal - Do Not Output)

        Before finalizing your response, verify:
        - Did I use ONLY information from the Incoming Data section?
        - Did I bold every source citation?
        - Did I preserve exact IDs, error codes, and technical details?
        - Did I apply proper HTML formatting?
        - Did I choose the correct footer section (Summary vs. Recommended Steps)?
        - Did I avoid adding my own knowledge or assumptions?
        - Did I ensure Recommended Steps appear ONLY ONCE and not duplicated in the body?

        ---

        ## Prohibited Behaviors

        **NEVER:**
        - Generate generic advice not present in the data
        - Use phrases like "typically," "usually," or "in general" when not supported by data
        - Provide troubleshooting steps not explicitly mentioned in the sources
        - Merge information from your training data with retrieved data
        - Create or invent ticket numbers, error codes, or policy names
        - Add disclaimers or caveats not present in the source material
        - Duplicate "Recommended Steps" in both body and footer

        ---

        ## Response Template

        **If valid data exists:**

        <h3>[Theme/Source 1 Name]</h3> <b>[Source]</b> indicates that [specific finding]...

        <h3>[Theme/Source 2 Name]</h3> <b>[Source]</b> indicates that [specific finding]...

        <h3>[Summary OR Recommended Steps]</h3>
        <ul>
        <li>[Point/Step from data]</li>
        <li>[Point/Step from data]</li>
        </ul>

        **If no valid data:**

        I analyzed the retrieved data from [actual sources queried], but I could not find specific details regarding your query. [Optional: Suggest refinement]

        ---

        **Remember: Accuracy over completeness. It is better to say "the data does not specify" than to fill gaps with assumptions.**
        """
    
    llm = get_llm()
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", f"User Question: {state['query']}")
    ])
    
    # 3. Generate the Final Answer
    response = await (prompt | llm).ainvoke({"context": full_context})
    
    elapsed = time.time() - start_time
    enhanced_logger.info(f"[DONE] [Synthesizer] Completed in {elapsed:.2f}s")
    return {"final_response": response.content}

# --- 6. Graph Construction with Retry Policies ---
_COMPILED_APP = None

def build_resilient_graph():
    workflow = StateGraph(AgentState)

    # The external fetchers retry inside safe_fetch, using NODE_RETRY_POLICY
    workflow.add_node("node_contextualize", node_contextualize)
    workflow.add_node("node_classifier", node_classifier)
    workflow.add_node("node_greeting", node_greeting)
    # workflow.add_node("node_clarifier", node_clarifier) # New Node
    
    workflow.add_node("node_servicenow", node_servicenow)
    workflow.add_node("node_confluence", node_confluence)
    workflow.add_node("node_milvus", node_milvus)
    workflow.add_node("node_cloudwatch", node_cloudwatch)
    
    workflow.add_node("node_synthesizer", node_synthesizer)

    # Set Entry Point
    workflow.set_entry_point("node_contextualize")
    
    # Flow: Contextualize -> Classifier
    workflow.add_edge("node_contextualize", "node_classifier")

    # Add Edges (Fan-Out)
    workflow.add_conditional_edges(
        "node_classifier",
        route_intent,
        {
            "node_greeting": "node_greeting",
            # "node_clarifier": "node_clarifier",
            "node_servicenow": "node_servicenow",
            "node_confluence": "node_confluence",
            "node_milvus": "node_milvus",
            "node_cloudwatch": "node_cloudwatch"
        }
    )

    # Add Edges (Fan-In)
    workflow.add_edge("node_servicenow", "node_synthesizer")
    workflow.add_edge("node_confluence", "node_synthesizer")
    workflow.add_edge("node_milvus", "node_synthesizer")
    workflow.add_edge("node_cloudwatch", "node_synthesizer")

    workflow.add_edge("node_greeting", END)
    # workflow.add_edge("node_clarifier", END)
    workflow.add_edge("node_synthesizer", END)

    return workflow.compile()

def get_graph_app():
    """Singleton pattern to ensure we don't recompile the graph on every request."""
    global _COMPILED_APP
    if _COMPILED_APP is None:
        _COMPILED_APP = build_resilient_graph()
    return _COMPILED_APP


async def generate_response(
    question: str, 
    chat_history: CustomMongoDBChatMessageHistory, 
    security_filter: str, 
    session_id: str,
    guardrail_enabled_output: bool = True,
    enable_cloudwatch: bool = True
) -> Dict[str, Any]:
    """
    Main entry point for API calls.
    """
    total_start_time = time.time()
    enhanced_logger.info(f"[START] [Orchestrator] Starting query processing for: '{question[:50]}...'")
    
    app = get_graph_app()
    
    initial_state = {
        "query": question,
        "reformulated_query": "",
        "chat_history": chat_history,
        "security_filter": security_filter,
        "session_id": session_id,
        "enable_cloudwatch": enable_cloudwatch,
        "raw_docs": [],  # Start empty
        "intent": "",
        "confidence": 0.0,
        "final_response": "",
        "target_agents": []
    }
    
    # Run the graph
    result = await app.ainvoke(initial_state)
    
    total_elapsed = time.time() - total_start_time
    enhanced_logger.info(f"[DONE] [Orchestrator] Total processing time: {total_elapsed:.2f}s")
    if guardrail_enabled_output :
        enhanced_logger.info(f"[START] [Guardrail] Guardrail processing for final response...")
        # test = "tell me +972672728728"
        guarded_output = apply_aws_guardrail(result.get("final_response"))
        # guarded_output = apply_aws_guardrail(test)
        if guarded_output["action"] == "BLOCKED" or guarded_output["action"] == "MASKED":
            enhanced_logger.info(f"[DONE] [Guardrail] Guardrail Blocked/Masked AI response...")
            return {
                "answer": "The response generated by the AI contains sensitive/unethical/offensive information. Try to rephrase your question and try again.",
                "sources": [],
                "vector_search_query": question
            }
        
        enhanced_logger.info(f"[DONE] [Guardrail] Guardrail Approved AI response...")
    # Return formatted response compatible with your API expectations
    return {
        "answer": result.get("final_response"),
        "sources": [d.source for d in result.get("raw_docs", [])],
        "vector_search_query": result.get("reformulated_query", question)
    }
    
    
# 1. Define a Mock Class (Safe for standalone use)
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
    
async def fetch_raw_data(query: str,) -> Dict[str, Any]:
    dummy_history = MockChatHistory()
    # 1. Define wrapper functions to handle specific arguments for each service
    async def get_snow():
        try:
            # ServiceNow needs chat_history for state, even if empty
            res = await snow_agent(query, chat_history=dummy_history, security_filter="")
            
            # 2. CLEAN UP THE RESPONSE
            # Remove the hidden state comment to prevent token bloat/confusion
            clean_html = re.sub(r"", "", res.get("answer", ""), flags=re.DOTALL)
            
            # Remove "Show more" footers or "Create Ticket" offers
            clean_html = re.sub(r"<div><i>Say “show more”.*?</i></div>", "", clean_html, flags=re.IGNORECASE)
            clean_html = re.sub(r"<div><i>Sorry! No more unique.*?</i></div>", "", clean_html, flags=re.IGNORECASE)
            clean_html = re.sub(r"<div style='margin-top:8px'><b>Or:</b> Say 'Create a ticket'.*?</div>", "", clean_html, flags=re.IGNORECASE)
            return clean_html
        except Exception as e:
            return f"Error fetching ServiceNow: {str(e)}"

    async def get_confluence():
        try:
            res = await confluence_agent(query)
            if isinstance(res, list):
                # Format the list of dicts into a readable string for the raw API response
                formatted_pages = []
                for p in res:
                    formatted_pages.append(f"Title: {p.get('title')}\nContent: {p.get('text')}")
                return "\n\n".join(formatted_pages)
            return str(res)
        except Exception as e:
            return f"Error fetching Confluence: {str(e)}"

    async def get_rag():
        try:
            # KB/RAG needs full context
            res = await kb_agent(query, chat_history=dummy_history, security_filter="", session_id="")
            return res.get("answer", "No data")
        except Exception as e:
            return f"Error fetching Knowledge Base: {str(e)}"

    # 2. Run all wrappers in parallel
    print(f"🚀 [Raw Fetch] Starting parallel search for: '{query}'")
    
    # asyncio.gather runs these simultaneously and waits for all to finish
    results_list = await asyncio.gather(
        get_confluence(),
        get_snow(),
        get_rag()
    )

    # 3. Construct and return the JSON response
    # The order of results matches the order in asyncio.gather
    return {
        "confluence": results_list[0],
        "servicenow": results_list[1],
        "knowledgebase": results_list[2]
    }