import json
import time
import asyncio
from typing import List, TypedDict, Literal, Dict, Any, Optional

from pydantic import BaseModel, Field
from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, END
from services.confluence_service import search_confluence


from utils.custom_chat_history import CustomMongoDBChatMessageHistory
from utils.llm_service import get_llm
from logger import enhanced_logger, log_execution_time
from config import config


class QueryClassifier(BaseModel):
    """Classify the user's question into one of three categories."""
    query_type: Literal[
        "greeting",
        "answerable_question",
        "needs_clarification"
    ] = Field(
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
        query_type: The type of query (greeting, answerable_question, needs_clarification)
        session_id: Session ID for tool caching
        sources: List of source URLs for the retrieved documents
    """
    original_question: str
    rewritten_question: str
    documents: List[dict]
    generation: str
    iterations: int
    chat_history: CustomMongoDBChatMessageHistory 
    needs_retrieval: bool
    query_type: str
    session_id: str
    sources: List[dict]


# --- Helper Functions ---
def build_context_from_confluence_docs(documents: List[dict]) -> str:
    """
    Build context string from Confluence documents.
    
    Args:
        documents: List of retrieved document dicts with 'text', 'title', 'source' keys
        
    Returns:
        Formatted context string
    """
    if not documents:
        return ""
    
    context_parts = []
    for doc in documents:
        title = doc.get('title', 'Unknown')
        text = doc.get('text', '')
        source = doc.get('source', '')
        
        context_parts.append(f"--- FROM CONFLUENCE PAGE: {title} ---\nSource: {source}\n\n{text}\n")
    
    return "\n".join(context_parts)


def extract_sources_from_docs(documents: List[dict]) -> List[dict]:
    """
    Extract source information from retrieved documents.
    
    Args:
        documents: List of retrieved document dicts
        
    Returns:
        List of source dicts with 'title' and 'url' keys
    """
    sources = []
    seen_urls = set()
    
    for doc in documents:
        source_url = doc.get('source', '')
        title = doc.get('title', 'Confluence Page')
        
        if source_url and source_url not in seen_urls:
            sources.append({
                "title": title,
                "url": source_url,
                "type": "confluence"
            })
            seen_urls.add(source_url)
    
    return sources


# --- 3. Define the Nodes for the LangGraph Agent ---
async def classify_query_node(state: GraphState) -> GraphState:
    """Classify the user query and generate an optimized query for retrieval if needed."""
    enhanced_logger.info("Confluence RAG | Classifying user query intent")
    
    llm = get_llm()
    # Use the async messages property
    history_messages = state["chat_history"].messages
    history_messages = history_messages[-10:]
    chat_history_text = "\n".join([
        f"Human: {msg.content}" if isinstance(msg, HumanMessage) else f"Assistant: {msg.content}" 
        for msg in history_messages
    ])
    
    # Determine the query type using structured output
    prompt = ChatPromptTemplate.from_template(
        """You are a query classifier for an AI assistant. Classify the user's question into one of these categories:
        
        1.  **greeting**: For hellos, thank you messages, or simple conversational exchanges.
        2.  **answerable_question**: For questions that can be answered using the Confluence knowledge base. This includes both troubleshooting questions (solving problems, following steps) and information retrieval questions (asking for specific facts or explanations).
        3.  **needs_clarification**: For questions that are unclear, ambiguous, or require more context from the user before they can be answered.
        
        Conversation History:
        {history}
        
        Current Question: {question}
        
        Classify this question."""
    )
    
    chain = prompt | llm.with_structured_output(QueryClassifier)
    response = await chain.ainvoke({"history": chat_history_text, "question": state["original_question"]})
    query_type = response.query_type
    
    enhanced_logger.info(f"Confluence RAG | Query classified as: {query_type}")
    
    needs_retrieval = query_type == "answerable_question"
    
    documents = []
    sources = []
    optimized_query = state["original_question"] 

    if needs_retrieval:
        # Resolve context from chat history ONLY when needed - detect topic changes
        query_prompt = ChatPromptTemplate.from_template(
                """You are a query optimization specialist. Your task is to transform the user's question into an optimized search query 
                for keyword-based search in a knowledge base.

                Context Analysis:
                {history}

                Current Question: {question}

                Instructions:
                1. If this is a continuation of the previous topic, incorporate relevant context from the conversation history
                2. If the user has shifted to a new topic, ignore previous context and focus solely on the new question
                3. PRESERVE the user's original keywords exactly - do NOT replace them with synonyms
                4. Focus on extracting key product names, technical terms, and specific phrases from the question

                Output Requirements:
                - Generate a concise query (2-10 words typically)
                - KEEP the exact words the user used (e.g., if user says "non-compliant", use "non-compliant" not "falsely classified")
                - Remove only filler words and conversational elements (like "please", "can you", "I want to know")
                - Maintain product names and technical terms exactly as stated

                Optimized Search Query:"""
                )
        query_chain = query_prompt | llm
        optimized_query_response = await query_chain.ainvoke({"history": chat_history_text, "question": state["original_question"]})
        optimized_query = optimized_query_response.content.strip()
        
        enhanced_logger.info(f"Confluence RAG | Searching with query: '{optimized_query}'")
        
        # Search Confluence using the optimized query
        search_result = await search_confluence(query=optimized_query)
        
        # Handle the search result - it can be a list of docs or a string error message
        if isinstance(search_result, list):
            documents = search_result
            sources = extract_sources_from_docs(documents)
            enhanced_logger.info(f"Confluence RAG | Retrieved {len(documents)} documents from knowledge base")
        elif isinstance(search_result, str):
            # It's an error message or "no results" message
            enhanced_logger.info(f"Confluence RAG | Search returned message: {search_result}")
            documents = []
            sources = []
        else:
            documents = []
            sources = []
    
    # Store the optimized query in the state
    return {
        **state, 
        "query_type": query_type, 
        "needs_retrieval": needs_retrieval, 
        "documents": documents,
        "rewritten_question": optimized_query,
        "sources": sources
    }


async def generate_answerable_question_node(state: GraphState) -> GraphState:
    """Generate answer for answerable questions - combines troubleshooting and info retrieval approaches."""
    enhanced_logger.info("Confluence RAG | Generating response for answerable question")
    
    llm = get_llm()
    question = state["original_question"]
    history_messages = state["chat_history"].messages
    chat_history_text = "\n".join([
        f"Human: {msg.content}" if isinstance(msg, HumanMessage) else f"Assistant: {msg.content}" 
        for msg in history_messages
    ])
    
    # Check if we have documents
    if not state.get("documents"):
        enhanced_logger.warning("Confluence RAG | No documents found | Generating fallback response")
        prompt = ChatPromptTemplate.from_template(
            """You are a professional AI assistant. The user asked a question, but no relevant documents were found in Confluence.
            
            IMPORTANT: First check if the user's question is about the conversation itself (e.g., "what was my last question?", "what did we talk about?", "summarize our conversation"). If so, answer based on the conversation history below.
            
            If the question requires document lookup and no relevant documents were found, politely inform the user that you cannot answer because the information is not available in the Confluence knowledge base.
            
            Conversation History:
            {history}
            
            Question:
            {question}
            
            Response:"""
        )
        chain = prompt | llm
        response = await chain.ainvoke({"history": chat_history_text, "question": question})
        return {**state, "generation": response.content.strip()}
    
    # Generate response with mixed persona (troubleshooting + info retrieval)
    enhanced_logger.info("Confluence RAG | Documents found | Building context and generating response")
    
    # Build context from Confluence documents
    context = build_context_from_confluence_docs(state["documents"])
    
    # Use simple LLM chain for Confluence (no agentic tools needed as we don't have hyperlinks like PDFs)
    prompt = ChatPromptTemplate.from_template(
        """You are a professional AI assistant. Answer the user's question based on the provided Confluence documentation context.
        
        ## STRICT VALIDATION (Do this FIRST before answering):
        1. Read the Document Context below carefully.
        2. Check if the context contains information DIRECTLY relevant to the user's question.
        3. If the context does NOT contain relevant information:
           - Respond with EXACTLY: "I don't have enough information in the Confluence documents to answer this question."
           - DO NOT add any additional text, suggestions, troubleshooting steps, or follow-up questions.
           - DO NOT offer to help in other ways.
           - Just output that single sentence and STOP.
        
        ## Instructions (ONLY if context IS relevant):
        1.  Use ONLY the information from the Document Context to provide a helpful, comprehensive answer.
        2.  For troubleshooting questions, provide clear, step-by-step instructions from the documents.
        3.  For information questions, provide direct, comprehensive answers.
        4.  Use HTML tags for formatting to make it readable on the frontend.
        5.  Keep responses concise (under 100 words unless the question requires detailed steps).
        
        ## Guardrails (CRITICAL):
        -   **Answer ONLY from retrieved documents**: Every piece of information MUST come from the Document Context.
        -   **No relevant context = Short decline only**: Just say "I don't have enough information in the Confluence documents to answer this question." Nothing more.
        -   **No speculation or general knowledge**: Do not use your training knowledge. Only use the context.
        -   **No unsolicited advice**: Do not offer troubleshooting tips that aren't in the documents.
        
        Conversation History:
        {history}
        
        Document Context:
        {context}
        
        Question:
        {question}
        
        Answer:"""
    )
    chain = prompt | llm
    
    # Log the context being sent to LLM
    enhanced_logger.info(
        f"[CONFLUENCE RAG] Generating answerable question response for: '{question[:80]}...'",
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
        f"[CONFLUENCE RAG] Completed answerable question response",
        extra_data={
            "answer_length_chars": len(response.content),
            "answer_preview": response.content[:300] + "..." if len(response.content) > 300 else response.content
        }
    )
    return {**state, "generation": response.content.strip()}


async def generate_needs_clarification_node(state: GraphState) -> GraphState:
    """Generate a response asking for clarification when the question is unclear."""
    enhanced_logger.info("Confluence RAG | Generating clarification request for ambiguous question")
    
    llm = get_llm()
    question = state["original_question"]
    history_messages = state["chat_history"].messages
    chat_history_text = "\n".join([
        f"Human: {msg.content}" if isinstance(msg, HumanMessage) else f"Assistant: {msg.content}" 
        for msg in history_messages
    ])
    
    prompt = ChatPromptTemplate.from_template(
        """You are a professional, friendly, and helpful AI assistant.
        The user's question is unclear, ambiguous, or needs more context. Please ask follow-up questions to clarify what they need.
        
        Conversation History:
        {history}
        
        User Input:
        {question}
        Please ask simple questions to clarify the user's intent. Don't ask too many questions at once or too complex questions. 
        Ask question in not more than 50 words
        Ask clarifying questions to better understand what the user needs:"""
    )
    chain = prompt | llm
    response = await chain.ainvoke({"history": chat_history_text, "question": question})
    return {**state, "generation": response.content.strip()}


async def generate_greeting_node(state: GraphState) -> GraphState:
    """Generate a conversational response for greetings."""
    enhanced_logger.info("Confluence RAG | Generating greeting response")
    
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
async def generate_answer_from_question(question: str, chat_history: CustomMongoDBChatMessageHistory, session_id: str = "") -> Dict[str, Any]:
    """
    Generate an answer from Confluence knowledge base and return a dictionary with answer and metadata.
    """
    start_time = time.time()
    
    workflow = StateGraph(GraphState)
    workflow.add_node("classify_query", classify_query_node)
    workflow.add_node("generate_greeting", generate_greeting_node)
    workflow.add_node("generate_answerable_question", generate_answerable_question_node)
    workflow.add_node("generate_needs_clarification", generate_needs_clarification_node)
    workflow.set_entry_point("classify_query")
    
    def route_to_generation(state):
        query_type = state["query_type"]
        if query_type == "greeting":
            return "generate_greeting"
        elif query_type == "answerable_question":
            return "generate_answerable_question"
        else:
            return "generate_needs_clarification"
    
    workflow.add_conditional_edges(
        "classify_query",
        route_to_generation,
        {
            "generate_greeting": "generate_greeting",
            "generate_answerable_question": "generate_answerable_question",
            "generate_needs_clarification": "generate_needs_clarification"
        }
    )
    
    # Connect all generation nodes to END
    workflow.add_edge("generate_greeting", END)
    workflow.add_edge("generate_answerable_question", END)
    workflow.add_edge("generate_needs_clarification", END)
    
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
        session_id=session_id,
        sources=[]
    )
    
    try:
        # Invoke the agent
        final_state = await app.ainvoke(initial_state)
        processing_time = time.time() - start_time
        
        return {
            "answer": final_state.get('generation', "I'm sorry, I encountered an error."),
            "vector_search_query": final_state.get("rewritten_question"),
            "processing_time": processing_time,
            "sources": final_state.get("sources", [])
        }
    except Exception as e:
        enhanced_logger.exception("An error occurred while running the Confluence RAG agent.", exc_info=e)
        raise Exception(f"Failed to generate answer with Confluence agent: {str(e)}")