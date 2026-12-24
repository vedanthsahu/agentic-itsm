import numpy as np
import json
import asyncio
from typing import List, Tuple, TypedDict, Literal,Dict, Any
from pydantic import BaseModel, Field
import time 

# LangChain and LangGraph Imports
from langchain_core.messages import HumanMessage, AIMessage
from utils.custom_chat_history import CustomMongoDBChatMessageHistory
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, END

# Project-specific Imports
from services.milvus_service import search_similar_vectors
from services.embedding_service import get_retrieval_model
from services.reranker_service import rerank_documents
from utils.llm_service import get_llm
from logger import enhanced_logger, log_execution_time
from config import config

# --- 1. Define the State and Structured Outputs for our Agent ---

# Using Pydantic for structured, validated output from our classification node.
class QueryClassifier(BaseModel):
    """Classify the user's question into one of three categories."""
    query_type: Literal["greeting", "troubleshooting", "info_retrieval"] = Field(
        description="The category of the user's query."
    )

class GraphState(TypedDict):
    """
    Represents the state of our graph.
    
    Attributes:
        original_question: The initial question from the user.
        rewritten_question: The question after being rewritten for better retrieval.
        documents: A list of retrieved documents.
        generation: The final generated answer.
        iterations: The number of times the retrieval loop has run.
        chat_history: The conversation history from MongoDB.
        needs_retrieval: Flag indicating if document retrieval is needed.
        query_type: The type of query (greeting, troubleshooting, info_retrieval)
        security_filter: Security filter for Milvus queries
        session_id: Session ID for tool caching
    """
    original_question: str
    rewritten_question: str
    documents: List[dict]
    generation: str
    iterations: int
    chat_history: CustomMongoDBChatMessageHistory 
    needs_retrieval: bool
    query_type: str
    security_filter: str
    session_id: str
    current_step_offset: int # Add this field

# --- 2. Define the "Tool" our Agent will Use ---
async def retrieve_documents(question: str, filter_expression: str) -> List[dict]:
    """
    A tool-like function to retrieve documents from the Milvus vector store and rerank them.
    """
    enhanced_logger.info(f"Retrieving documents for question: '{question}'")
    
    retrieval_model = get_retrieval_model()

    query_embedding = await asyncio.to_thread(
        retrieval_model.encode, question, convert_to_tensor=False
    )
    
    # Search for similar vectors in Milvus, passing the filter
    retrieved_docs = await search_similar_vectors(
        query_embedding, 
        top_k=config.SEARCH_TOP_K,
        filter_expression=filter_expression
    )
    
    enhanced_logger.info(f"Retrieved {len(retrieved_docs)} documents for reranking.")
    
    if not retrieved_docs:
        return []

    # Rerank the documents using the reranker (now async)
    reranked_docs = await rerank_documents(question, retrieved_docs, top_k=config.RERANK_TOP_K)
    enhanced_logger.info(f"After reranking, keeping top {len(reranked_docs)} documents.")
    
    return reranked_docs

# --- 3. Helper Functions for Agentic Tool Support ---
async def check_for_hyperlinks(documents: List[dict]) -> Dict[str, Dict]:
    """
    Check if any retrieved documents have hyperlinks (linked_page_ids).
    
    Returns:
        Dict mapping pdf_id -> {"file_id": str, "pages": List[int]}
    """
    linked_pages_by_pdf: Dict[str, Dict] = {}
    
    for doc in documents:
        file_id = doc.get("file_id")
        pdf_id = doc.get("pdf_id") or doc.get("filename", "").replace(".pdf", "")
        linked_page_ids = doc.get("linked_page_ids")
        page_number = doc.get("page_number")
        
        if file_id and pdf_id and linked_page_ids:
            try:
                if isinstance(linked_page_ids, str):
                    page_list = json.loads(linked_page_ids)
                else:
                    page_list = linked_page_ids
                
                if page_list:
                    if pdf_id not in linked_pages_by_pdf:
                        linked_pages_by_pdf[pdf_id] = {"file_id": file_id, "pages": []}
                    # Only add pages we haven't already added
                    for page_num in page_list:
                        if page_num != page_number and page_num not in linked_pages_by_pdf[pdf_id]["pages"]:
                            linked_pages_by_pdf[pdf_id]["pages"].append(page_num)
            except:
                pass
    
    return linked_pages_by_pdf


async def build_context_with_images(documents: List[dict]) -> str:
    """
    Build context string from documents with page-level image descriptions.
    
    Args:
        documents: List of retrieved document chunks
        
    Returns:
        Formatted context string with section paths and image descriptions
    """
    from services.page_metadata_service import get_pages_metadata
    from utils.database import get_database
    
    # Collect unique (file_id, page_number) pairs - use covered_pages if available
    pages_to_fetch = {}
    for doc in documents:
        file_id = doc.get('file_id')
        page_num = doc.get('page_number')
        
        # Use covered_pages if available (all pages this chunk spans), fall back to page_number
        covered_pages_str = doc.get('covered_pages')
        if covered_pages_str:
            try:
                import json
                covered_pages = json.loads(covered_pages_str) if isinstance(covered_pages_str, str) else covered_pages_str
            except:
                covered_pages = [page_num] if page_num else []
        else:
            covered_pages = [page_num] if page_num else []
        
        enhanced_logger.debug(
            f"[IMAGE DEBUG] Doc chunk - file_id: {file_id}, page_number: {page_num}, "
            f"covered_pages: {covered_pages}, filename: {doc.get('filename')}, text_preview: {doc.get('text', '')[:80]}..."
        )
        
        if file_id and covered_pages:
            if file_id not in pages_to_fetch:
                pages_to_fetch[file_id] = set()
            for cp in covered_pages:
                pages_to_fetch[file_id].add(cp)
    
    # Loging the pages we're requesting
    for file_id, page_nums in pages_to_fetch.items():
        enhanced_logger.debug(
            f"[IMAGE DEBUG] Requesting pages {sorted(page_nums)} for file_id: {file_id}"
        )
    
    # Fetch page metadata for all pages
    page_metadata_by_file = {}
    total_pages_with_metadata = 0
    for file_id, page_nums in pages_to_fetch.items():
        metadata = await get_pages_metadata(file_id, list(page_nums))
        if metadata:
            page_metadata_by_file[file_id] = metadata
            total_pages_with_metadata += len(metadata)
    
    enhanced_logger.info(f"[CONTEXT] Fetched metadata for {total_pages_with_metadata} pages from {len(page_metadata_by_file)} files")
    
    context = ""
    pages_with_images_seen = set()  # Track (file_id, page_num) to avoid duplicates
    total_images_in_context = 0
    
    for doc in documents:
        file_id = doc.get('file_id')
        page_num = doc.get('page_number')
        section_path = doc.get('section_path', '')
        section_header = f"--- FROM SECTION: {section_path} ---\n" if section_path else ""
        context += f"{section_header}--- Source: {doc.get('filename', 'Unknown')} (Page {page_num if page_num else 'N/A'}) ---\n{doc['text']}\n\n"
        
        # Get all covered pages for this chunk
        covered_pages_str = doc.get('covered_pages')
        if covered_pages_str:
            try:
                covered_pages = json.loads(covered_pages_str) if isinstance(covered_pages_str, str) else covered_pages_str
            except:
                covered_pages = [page_num] if page_num else []
        else:
            covered_pages = [page_num] if page_num else []
        
        # Add page-level image descriptions for ALL covered pages (not just page_number)
        if file_id and covered_pages:
            for cp in covered_pages:
                if (file_id, cp) not in pages_with_images_seen:
                    if file_id in page_metadata_by_file and cp in page_metadata_by_file[file_id]:
                        img_descs = page_metadata_by_file[file_id][cp].get('image_descriptions', [])
                        if img_descs:
                            context += f"=== IMAGES ON PAGE {cp} ===\n"
                            for i, desc in enumerate(img_descs, 1):
                                context += f"[Image {i}]: {desc}\n"
                                # Log each image being added to context
                                desc_preview = (desc[:100] + '...') if len(desc) > 100 else desc
                                enhanced_logger.info(
                                    f"[CONTEXT IMAGE] Page {cp} Image {i}: {desc_preview}"
                                )
                            context += "=== END IMAGES ===\n\n"
                            pages_with_images_seen.add((file_id, cp))
                            total_images_in_context += len(img_descs)
    
    if total_images_in_context > 0:
        enhanced_logger.info(f"[CONTEXT] Added {total_images_in_context} image descriptions from {len(pages_with_images_seen)} pages to context")
    
    return context

async def generate_with_agentic_tools(
    question: str,
    context_text: str,
    linked_pages_by_pdf: Dict[str, Dict],
    chat_history_text: str,
    persona_prompt: str,
    session_id: str
) -> str:
    """
    Generate answer using agentic tools when hyperlinks are detected.
    """
    from langgraph.prebuilt import create_react_agent
    from services.multimodal_rag_tools import get_tools
    
    llm = get_llm()
    tools = get_tools(session_id=session_id, pdf_id_to_file_id={pdf_id: data["file_id"] for pdf_id, data in linked_pages_by_pdf.items()})
    
    # Build linked pages instruction
    linked_pages_instruction = ""
    if linked_pages_by_pdf:
        parts = []
        for pdf_id, data in linked_pages_by_pdf.items():
            pages = data.get("pages", [])
            if pages:
                parts.append(f"  - Document '{pdf_id}' pages: {sorted(pages)}")
        
        if parts:
            linked_pages_instruction = f"""
AVAILABLE HYPERLINKS: The retrieved context contains internal links to these pages:
{chr(10).join(parts)}

IMPORTANT: Only use the fetch_pdf_pages tool if the initial context below does NOT contain enough information to answer the question. 
Do NOT fetch pages just because they are listed - only fetch if you genuinely need more information.

Tool usage: fetch_pdf_pages(pdf_name, [page1, page2, ...])
Example: fetch_pdf_pages("CP_CME_AdminGuide", [67, 68, 99])
Note: You can fetch multiple pages in a single call - this is more efficient!
"""
    
    # Include conversation history section only if there is history
    history_section = ""
    if chat_history_text and chat_history_text.strip():
        history_section = f"""
Conversation History (use this to answer questions about previous messages):
{chat_history_text}
"""
    
    system_prompt = f"""{persona_prompt}

{linked_pages_instruction}

Note: Icon descriptions appear inline in the text as [icon name], e.g., "[Settings gear icon]".
Section headers like "--- FROM SECTION: ... ---" indicate the document section each piece of content comes from.
{history_section}
Here is the initial context from the document:
{context_text}

Based on this context and any additional pages you fetch, answer the user's question thoroughly."""
    
    # Log the context being sent to the agent
    enhanced_logger.info(
        f"[AGENTIC RAG] Starting agent for question: '{question[:100]}...'",
        extra_data={
            "question": question,
            "context_length_chars": len(context_text),
            "history_length_chars": len(chat_history_text) if chat_history_text else 0,
            "available_hyperlinks": {pdf_id: data.get("pages", []) for pdf_id, data in linked_pages_by_pdf.items()},
            "system_prompt_preview": system_prompt[:500] + "..." if len(system_prompt) > 500 else system_prompt
        }
    )
    
    react_agent = create_react_agent(llm, tools, prompt=system_prompt)
    
    from langchain_core.messages import HumanMessage, ToolMessage, AIMessage as LangAIMessage
    result = await react_agent.ainvoke({"messages": [HumanMessage(content=question)]})
    
    # Collect tool calls for summary (no per-call logging - tool itself logs)
    tool_calls_log = []
    for msg in result["messages"]:
        if hasattr(msg, 'tool_calls') and msg.tool_calls:
            for tc in msg.tool_calls:
                tool_name = tc.get("name", "unknown")
                args = tc.get("args", {})
                tool_calls_log.append({
                    "tool_name": tool_name,
                    "arguments": args
                })
    
    # Extract final response
    final_message = result["messages"][-1]
    
    # Log final answer summary
    enhanced_logger.info(
        f"[AGENTIC RAG] Completed - {len(tool_calls_log)} tool calls made",
        extra_data={
            "tool_calls": tool_calls_log,
            "answer_length_chars": len(final_message.content),
            "answer_preview": final_message.content[:300] + "..." if len(final_message.content) > 300 else final_message.content
        }
    )
    
    return final_message.content


# --- 3. Define the Nodes for the Enhanced LangGraph Agent ---
# async def classify_query_node(state: GraphState) -> GraphState:
#     """Classify the user query and generate an optimized query for retrieval if needed."""
#     enhanced_logger.info("---AGENT NODE: CLASSIFY QUERY---")
    
#     llm = get_llm()
#     # Use the async messages property
#     history_messages = state["chat_history"].messages
#     history_messages = history_messages[-10:]
#     chat_history_text = "\n".join([
#         f"Human: {msg.content}" if isinstance(msg, HumanMessage) else f"Assistant: {msg.content}" 
#         for msg in history_messages
#     ])
    
#     # Determine the query type using structured output
#     prompt = ChatPromptTemplate.from_template(
#         """You are a query classifier for an AI assistant. Classify the user's question into one of these categories:
        
#         1.  **greeting**: For hellos, thank you messages, or simple conversational exchanges.
#         2.  **troubleshooting**: For questions that involve solving a problem, following steps, or diagnostic processes.
#         3.  **info_retrieval**: For questions that ask for specific information, facts, or explanations without step-by-step guidance.
        
#         Conversation History:
#         {history}
        
#         Current Question: {question}
        
#         Classify this question."""
#     )
    
#     chain = prompt | llm.with_structured_output(QueryClassifier)
#     response = await chain.ainvoke({"history": chat_history_text, "question": state["original_question"]})
#     query_type = response.query_type
    
#     enhanced_logger.info(f"--- Query classified as: {query_type} ---")
    
#     needs_retrieval = query_type in ["troubleshooting", "info_retrieval"]
    
#     documents = []
#     optimized_query = state["original_question"] 

#     if needs_retrieval:
#         query_prompt = ChatPromptTemplate.from_template(
#             """Given the conversation history and the user's question, create an optimized query for document retrieval.
#             If the chat history indicates that the agent has asked the user to perform an action, the optimized query should focus on what might come next.
#             Otherwise, the query should be optimized for information retrieval.

#             Conversation History:
#             {history}
            
#             User's Question: {question}
            
#             Optimized Query for Retrieval:"""
#         )
#         query_chain = query_prompt | llm
#         optimized_query_response = await query_chain.ainvoke({"history": chat_history_text, "question": state["original_question"]})
#         optimized_query = optimized_query_response.content.strip()
        
#         enhanced_logger.info(f"--- Using optimized query: '{optimized_query}' ---")
#         security_filter = state.get("security_filter", "")
#         documents = await retrieve_documents(optimized_query, security_filter)
    
#     # Store the optimized query in the state
#     return {
#         **state, 
#         "query_type": query_type, 
#         "needs_retrieval": needs_retrieval, 
#         "documents": documents,
#         "rewritten_question": optimized_query
#     }

async def classify_query_node(state: GraphState) -> GraphState:
    """
    Classify query and generate a de-contextualized standalone query for retrieval.
    This prevents 'context poisoning' by ensuring the retrieval model only sees 
    the core intent, not the conversational noise.
    """
    enhanced_logger.info("---AGENT NODE: CLASSIFY & DE-CONTEXTUALIZE---")
    
    llm = get_llm()
    # Limit history for classification to prevent drift from very old messages
    history_messages = state["chat_history"].messages[-5:] 
    chat_history_text = "\n".join([
        f"Human: {msg.content}" if isinstance(msg, HumanMessage) else f"Assistant: {msg.content}" 
        for msg in history_messages
    ])
    
    # 1. Classification Step
    classification_prompt = ChatPromptTemplate.from_template(
        """You are an expert intent classifier. Given the chat history and the current question, 
        categorize the intent into exactly one of: 'greeting', 'troubleshooting', or 'info_retrieval'
        
        1.  **greeting**: For hellos, thank you messages, or simple conversational exchanges.
        2.  **troubleshooting**: For questions that involve solving a problem, following steps, or diagnostic processes.
        3.  **info_retrieval**: For questions that ask for specific information, facts, or explanations without step-by-step guidance.
        
        History: {history}
        Question: {question}"""
    )
    
    classification_chain = classification_prompt | llm.with_structured_output(QueryClassifier)
    classification_response = await classification_chain.ainvoke({
        "history": chat_history_text, 
        "question": state["original_question"]
    })
    query_type = classification_response.query_type
    
    # 2. De-contextualization Step (The Fix)
    needs_retrieval = query_type in ["troubleshooting", "info_retrieval"]
    optimized_query = state["original_question"]
    documents = []

    if needs_retrieval:
        # This prompt forces the LLM to strip away "poison" like previous refusals
        decontext_prompt = ChatPromptTemplate.from_template(
            """Given the following conversation and a follow-up question, rephrase the 
            follow-up question to be a STANDALONE search query. 
            
            - Strip out conversational filler and focus on the technical intent.
            - If the user refers to 'it', 'this', or 'that', resolve these references using the history.
            - IGNORE any previous messages where the assistant said it couldn't find info.
            - The goal is a clean, precise query for a vector database.

            Chat History:
            {history}
            
            Follow-up Question: {question}
            
            Standalone Search Query:"""
        )
        
        decontext_chain = decontext_prompt | llm
        optimized_query_response = await decontext_chain.ainvoke({
            "history": chat_history_text, 
            "question": state["original_question"]
        })
        optimized_query = optimized_query_response.content.strip()
        
        enhanced_logger.info(f"--- De-contextualized Query: '{optimized_query}' ---")
        
        # 3. Retrieval Step
        security_filter = state.get("security_filter", "")
        documents = await retrieve_documents(optimized_query, security_filter)
    
    return {
        **state, 
        "query_type": query_type, 
        "needs_retrieval": needs_retrieval, 
        "documents": documents,
        "rewritten_question": optimized_query
    }

async def generate_troubleshooting_node(state: GraphState) -> GraphState:
    """Generate answer with troubleshooting persona - step-by-step guidance."""
    enhanced_logger.info("---AGENT NODE: GENERATE TROUBLESHOOTING RESPONSE---")
    
    llm = get_llm()
    question = state["original_question"]
    history_messages = state["chat_history"].messages
    step_offset = state.get("current_step_offset", 0)
    
    # We want to show the next 3 steps
    s1 = step_offset + 1
    s2 = step_offset + 2
    s3 = step_offset + 3
    
    chat_history_text = "\n".join([
        f"Human: {msg.content}" if isinstance(msg, HumanMessage) else f"Assistant: {msg.content}" 
        for msg in history_messages
    ])
    
    # Check if we have documents
    if not state.get("documents"):
        enhanced_logger.warning("---GENERATE: No documents found for troubleshooting. Stating inability to answer.---")
        prompt = ChatPromptTemplate.from_template(
            """You are a professional AI assistant for troubleshooting. The user asked a question, but no relevant documents were found.
            
            IMPORTANT: First check if the user's question is about the conversation itself (e.g., "what was my last question?", "what did we talk about?", "summarize our conversation"). If so, answer based on the conversation history below.
            
            If the question requires document lookup and no relevant documents were found, politely inform the user that you cannot answer because the information is not available in the documents.
            
            Conversation History:
            {history}
            
            Question:
            {question}
            
            Response:"""
        )
        chain = prompt | llm
        response = await chain.ainvoke({"history": chat_history_text, "question": question})
        return {**state, "generation": response.content.strip()}
    
    # Generate response with troubleshooting persona
    enhanced_logger.info("---GENERATE: Documents found. Generating troubleshooting response.")
    
    # Build context with section paths and image descriptions
    context = await build_context_with_images(state["documents"])
    
    # Check for hyperlinks and use agentic tools if needed
    linked_pages_by_file = await check_for_hyperlinks(state["documents"])
    
    if linked_pages_by_file and state.get("session_id"):
        enhanced_logger.info(f"Hyperlinks detected, using agentic tools: {linked_pages_by_file}")
        persona_prompt = """You are a professional AI assistant for troubleshooting. Answer the user's question based on the provided context.

        # Instructions:
        1. If the context contains relevant information for the question, use it to provide a helpful answer.
        2. If the context doesn't contain relevant information, respond with: "I don't have enough information in the documents to answer this question."
        3. For troubleshooting steps, provide clear, step-by-step instructions.
        4. Use HTML tags for formatting to make it readable on the frontend.
        5. Be empathetic and polite in your responses.
        6. Always walk the user through one step at a time, waiting for their response before moving to the next step.
        7. You can always refer to the conversation history for additional context or previous steps.
        8. Your response will be used for voice synthesis, so keep it concise, clear, and voice-friendly. Do not answer in more than 70 words.

        ## Guardrails 
        - Answer only from retrieved documents: The system must base every response strictly on the provided source documents.
        - No documents → No answer: If no relevant documents are retrieved, the system must decline to answer.
        - Avoid speculation: Do not generate or infer information beyond what is supported by the available documents."""
        
        answer = await generate_with_agentic_tools(
            question,
            context,
            linked_pages_by_file,
            chat_history_text,
            persona_prompt,
            state.get("session_id", "")
        )
        return {**state, "generation": answer}
    
    # Use simple LLM chain (no tools needed)
    prompt = ChatPromptTemplate.from_template(
        """You are a professional AI assistant for troubleshooting. Answer the user's question based on the provided context.
        
        # Instructions:
        1.  If the context contains relevant information for the question, use it to provide a helpful answer.
        2.  If the context doesn't contain relevant information, respond with: "I don't have enough information in the documents to answer this question."  
        3.  Be empathetic and polite in your responses.
        4.  You can always refer to the conversation history for additional context or previous steps.
        5.  Your response will be used for voice synthesis, so keep it concise, clear, and voice-friendly. Do not answer in more than 70 words.
        
        **Identify Next Steps**: Look at the document context. Find the steps immediately following step {step_offset}.
        **Chunking (VOICE-FIRST)**:
        - Continue from where the user left off after step {step_offset}.
        - Choose the next 1–2 actions that logically belong together.
        - If the procedure is very simple, you may include up to 3 actions, but ONLY if it still sounds natural spoken aloud.
        - Never label them as "Step {s1}" etc. Do NOT use the word "Step".

        **OUTPUT STYLE (HUMAN CONVERSATION)**:
        - You MUST use HTML tags (no Markdown).
        - Do NOT format as numbered steps.
        - Use a conversational paragraph style with natural transitions.
        - Use short sentences that are easy to listen to.
        - Add small, realistic fillers and empathy (lightly).
        - End with a friendly check-in question so the user can respond.

        **Allowed HTML formats**:
        - Prefer:
        <p>...</p>
        <p>...</p>
        - If you need a list, use:
        <ul>
            <li>...</li>
            <li>...</li>
        </ul>
        But NEVER include "Step X:" inside list items.
        
        ## Guardrails 
        -   **Answer only from retrieved documents**: The system must base every response strictly on the provided source documents.  
        -   **No documents → No answer**: If no relevant documents are retrieved, the system must decline to answer.  
        -   **Avoid speculation**: Do not generate or infer information beyond what is supported by the available documents.  
        
        Conversation History:
        {history}
        
        Document Context:
        {context}
        
        Question:
        {question}
        
        Answer:"""
    )
    chain = prompt | llm
    
    # Log the context being sent to LLM (non-agentic flow)
    enhanced_logger.info(
        f"[NON-AGENTIC RAG] Generating troubleshooting response for: '{question[:80]}...'",
        extra_data={
            "question": question,
            "context_length_chars": len(context),
            "history_length_chars": len(chat_history_text),
            # "context_preview": context[:500] + "..." if len(context) > 500 else context
            "context_preview": context
        }
    )
    
    response = await chain.ainvoke({
        "history": chat_history_text,
        "context": context,
        "question": question,
        "step_offset": step_offset,
        "s1": s1,
        "s2": s2,
        "s3": s3
    })
    
    enhanced_logger.info(
        f"[NON-AGENTIC RAG] Completed troubleshooting response",
        extra_data={
            "answer_length_chars": len(response.content),
            # "answer_preview": response.content[:300] + "..." if len(response.content) > 300 else response.content
            "answer_preview": response.content
        }
    )
    return {**state, "generation": response.content.strip()}

async def generate_info_retrieval_node(state: GraphState) -> GraphState:
    """Generate answer with info retrieval persona - direct answers without step-by-step."""
    enhanced_logger.info("---AGENT NODE: GENERATE INFO RETRIEVAL RESPONSE---")
    
    llm = get_llm()
    question = state["original_question"]
    history_messages = state["chat_history"].messages
    chat_history_text = "\n".join([
        f"Human: {msg.content}" if isinstance(msg, HumanMessage) else f"Assistant: {msg.content}" 
        for msg in history_messages
    ])
    
    # Check if we have documents
    if not state.get("documents"):
        enhanced_logger.warning("---GENERATE: No documents found for info retrieval. Stating inability to answer.---")
        # No documents found - but still check if user is asking about conversation history
        prompt = ChatPromptTemplate.from_template(
            """You are a professional AI assistant. The user asked a question, but no relevant documents were found.
            
            IMPORTANT: First check if the user's question is about the conversation itself (e.g., "what was my last question?", "what did we talk about?", "summarize our conversation"). If so, answer based on the conversation history below.
            
            If the question requires document lookup and no relevant documents were found, politely inform the user that you cannot answer because the information is not available in the documents.
            
            Conversation History:
            {history}
            
            Question:
            {question}
            
            Response:"""
        )
        chain = prompt | llm
        response = await chain.ainvoke({"history": chat_history_text, "question": question})
        return {**state, "generation": response.content.strip()}
    
    # Generate response with info retrieval persona
    enhanced_logger.info("---GENERATE: Documents found. Generating info retrieval response.")
    
    # Build context with section paths and image descriptions
    context = await build_context_with_images(state["documents"])
    
    # Check for hyperlinks and use agentic tools if needed
    linked_pages_by_file = await check_for_hyperlinks(state["documents"])
    
    if linked_pages_by_file and state.get("session_id"):
        enhanced_logger.info(f"Hyperlinks detected, using agentic tools: {linked_pages_by_file}")
        persona_prompt = """You are a professional AI assistant. Answer the user's question based on the provided context.

        # Instructions:
        1. If the context contains relevant information for the question, use it to provide a direct, comprehensive answer.
        2. If the context doesn't contain relevant information, respond with: "I don't have enough information in the documents to answer this question."
        3. Use HTML tags for formatting to make it readable on the frontend.
        4. Be professional and concise in your responses.
        5. You can refer to the conversation history for additional context.

        ## Guardrails 
        - Answer only from retrieved documents: The system must base every response strictly on the provided source documents.
        - No documents → No answer: If no relevant documents are retrieved, the system must decline to answer.
        - Avoid speculation: Do not generate or infer information beyond what is supported by the available documents."""
        
        answer = await generate_with_agentic_tools(
            question,
            context,
            linked_pages_by_file,
            chat_history_text,
            persona_prompt,
            state.get("session_id", "")
        )
        return {**state, "generation": answer}
    
    # Use simple LLM chain (no tools needed)
    prompt = ChatPromptTemplate.from_template(
        """You are a professional AI assistant. Answer the user's question based on the provided context.
        
        # Instructions:
        1.  If the context contains relevant information for the question, use it to provide a direct, comprehensive answer.
        2.  If the context doesn't contain relevant information, respond with: "I don't have enough information in the documents to answer this question."
        3.  Use HTML tags for formatting to make it readable on the frontend.
        4.  Be professional and concise in your responses.
        5.  You can refer to the conversation history for additional context.

        ## Guardrails 
        -   **Answer only from retrieved documents**: The system must base every response strictly on the provided source documents.  
        -   **No documents → No answer**: If no relevant documents are retrieved, the system must decline to answer.  
        -   **Avoid speculation**: Do not generate or infer information beyond what is supported by the available documents. 
        
        Conversation History:
        {history}
        
        Document Context:
        {context}
        
        Question:
        {question}
        
        Answer:"""
    )
    chain = prompt | llm
    
    # Log the context being sent to LLM (non-agentic flow)
    enhanced_logger.info(
        f"[NON-AGENTIC RAG] Generating info retrieval response for: '{question[:80]}...'",
        extra_data={
            "question": question,
            "context_length_chars": len(context),
            "history_length_chars": len(chat_history_text),
            "context_preview": context[:500] + "..." if len(context) > 500 else context
        }
    )
    
    response = await chain.ainvoke({
        "history": chat_history_text,
        "context": context,
        "question": question
    })
    
    enhanced_logger.info(
        f"[NON-AGENTIC RAG] Completed info retrieval response",
        extra_data={
            "answer_length_chars": len(response.content),
            "answer_preview": response.content[:300] + "..." if len(response.content) > 300 else response.content
        }
    )
    return {**state, "generation": response.content.strip()}

async def generate_greeting_node(state: GraphState) -> GraphState:
    """Generate a conversational response for greetings."""
    enhanced_logger.info("---AGENT NODE: GENERATE GREETING RESPONSE---")
    
    llm = get_llm()
    question = state["original_question"]
    history_messages = state["chat_history"].messages
    chat_history_text = "\n".join([
        f"Human: {msg.content}" if isinstance(msg, HumanMessage) else f"Assistant: {msg.content}" 
        for msg in history_messages
    ])
    
    prompt = ChatPromptTemplate.from_template(
        """You are a professional, friendly, and helpful AI assistant.
        The user's input is a greeting or simple conversational exchange. Please respond naturally and politely.
        
        Conversation History:
        {history}
        
        User Input:
        {question}
        
        Answer:"""
    )
    chain = prompt | llm
    response = await chain.ainvoke({"history": chat_history_text, "question": question})
    return {**state, "generation": response.content.strip()}

# --- 4. The Main Function to Build and Run the Agent ---
@log_execution_time(logger_method='info')
async def generate_answer_from_question(question: str, chat_history: CustomMongoDBChatMessageHistory, security_filter: str, session_id: str = "", current_step: int = 0) -> Dict[str, Any]:
    """
    Generate an answer and return a dictionary with answer and metadata.
    """
    start_time = time.time()
    
    workflow = StateGraph(GraphState)
    workflow.add_node("classify_query", classify_query_node)
    workflow.add_node("generate_greeting", generate_greeting_node)
    workflow.add_node("generate_troubleshooting", generate_troubleshooting_node)
    workflow.add_node("generate_info_retrieval", generate_info_retrieval_node)
    workflow.set_entry_point("classify_query")
    
    def route_to_generation(state):
        query_type = state["query_type"]
        if query_type == "greeting":
            return "generate_greeting"
        elif query_type == "troubleshooting":
            return "generate_troubleshooting"
        else:
            return "generate_info_retrieval"
    
    workflow.add_conditional_edges(
        "classify_query",
        route_to_generation,
        {
            "generate_greeting": "generate_greeting",
            "generate_troubleshooting": "generate_troubleshooting",
            "generate_info_retrieval": "generate_info_retrieval"
        }
    )
    
    # Connect all generation nodes to END
    workflow.add_edge("generate_greeting", END)
    workflow.add_edge("generate_troubleshooting", END)
    workflow.add_edge("generate_info_retrieval", END)
    
    # Compile the graph into a runnable application
    app = workflow.compile()
    
    # Prepare the initial state for the agent
    initial_state = GraphState(
        original_question=question, 
        rewritten_question="", 
        documents=[], 
        generation="", 
        iterations=0,
        chat_history=chat_history,
        needs_retrieval=False,
        query_type="",
        security_filter=security_filter,
        session_id=session_id,
        current_step=current_step
    )
    
    try:
        # Invoke the agent
        final_state = await app.ainvoke(initial_state)
        processing_time = time.time() - start_time
        
        return {
            "answer": final_state.get('generation', "I'm sorry, I encountered an error."),
            "vector_search_query": final_state.get("rewritten_question"),
            "processing_time": processing_time
        }
    except Exception as e:
        enhanced_logger.exception("An error occurred while running the enhanced RAG agent.", exc_info=e)
        raise Exception(f"Failed to generate answer with agent: {str(e)}")

# --- 5. Visualization Code (Optional) ---
def visualize_agent():
    """Generate a visualization of the enhanced agent workflow."""
    try:
        from IPython.display import Image
        
        # Define the enhanced graph workflow
        workflow = StateGraph(GraphState)
        
        # Add the nodes
        workflow.add_node("classify_query", classify_query_node)
        workflow.add_node("generate_greeting", generate_greeting_node)
        workflow.add_node("generate_troubleshooting", generate_troubleshooting_node)
        workflow.add_node("generate_info_retrieval", generate_info_retrieval_node)
        
        # Define the edges and control flow
        workflow.set_entry_point("classify_query")
        
        # Add conditional routing based on query type
        def route_to_generation(state):
            query_type = state["query_type"]
            if query_type == "greeting":
                return "generate_greeting"
            elif query_type == "troubleshooting":
                return "generate_troubleshooting"
            else:  
                return "generate_info_retrieval"
        
        workflow.add_conditional_edges(
            "classify_query",
            route_to_generation,
            {
                "generate_greeting": "generate_greeting",
                "generate_troubleshooting": "generate_troubleshooting",
                "generate_info_retrieval": "generate_info_retrieval"
            }
        )
        
        # Connect all generation nodes to END
        workflow.add_edge("generate_greeting", END)
        workflow.add_edge("generate_troubleshooting", END)
        workflow.add_edge("generate_info_retrieval", END)
        
        # Compile the graph
        app = workflow.compile()
        
        # Get PNG visualization
        return Image(app.get_graph().draw_mermaid_png())
    except Exception as e:
        enhanced_logger.error(f"Error generating visualization: {e}",exc_info=True)
        return None