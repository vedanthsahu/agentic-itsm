import asyncio
import numpy as np
from typing import List, Tuple, TypedDict, Literal,Dict, Any
from pydantic import BaseModel, Field
import time 

# LangChain and LangGraph Imports
from langchain_core.messages import HumanMessage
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
    """Classify the user's question into one of two categories."""
    query_type: Literal["greeting", "info_retrieval"] = Field(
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
        chat_history: The conversation history from MongoDB.
        query_type: The type of query (greeting, info_retrieval).
        security_filter: The Milvus filter expression for data access.
    """
    original_question: str
    rewritten_question: str
    documents: List[dict]
    generation: str
    chat_history: CustomMongoDBChatMessageHistory 
    query_type: str
    security_filter: str

# --- 2. Define the "Tool" our Agent will Use ---
async def retrieve_documents(question: str, filter_expression: str) -> List[dict]:
    """
    A tool-like function to retrieve documents from the Milvus vector store and rerank them.
    """
    enhanced_logger.info(f"Retrieving documents for question: '{question}' with filter: '{filter_expression}'")
    
    retrieval_model = get_retrieval_model()
    query_embedding = await asyncio.to_thread(retrieval_model.encode, question, convert_to_tensor=False)
    
    # Search for similar vectors in Milvus, passing the filter
    retrieved_docs = await search_similar_vectors(
        query_embedding, 
        top_k=config.SEARCH_TOP_K,
        filter_expression=filter_expression
    )
    
    enhanced_logger.info(f"Retrieved {len(retrieved_docs)} documents for reranking.")
    
    if not retrieved_docs:
        return []

    # Rerank the documents using the reranker
    reranked_docs = await rerank_documents(question, retrieved_docs, top_k=config.RERANK_TOP_K)
    enhanced_logger.info(f"After reranking, keeping top {len(reranked_docs)} documents.")
    
    return reranked_docs

# --- 3. Define the Nodes for the LangGraph Agent ---
async def classify_query_node(state: GraphState) -> GraphState:
    """Classify the user query and generate an optimized query for retrieval if needed."""
    enhanced_logger.info("---SNOW AGENT NODE: CLASSIFY QUERY---")
    
    llm = get_llm()
    history_messages = state["chat_history"].messages[-10:]
    chat_history_text = "\n".join([
        f"Human: {msg.content}" if isinstance(msg, HumanMessage) else f"Assistant: {msg.content}" 
        for msg in history_messages
    ])
    
    # Determine the query type using structured output
    prompt = ChatPromptTemplate.from_template(
        """You are a query classifier for an AI assistant that answers questions from structured data (like ServiceNow tickets). Classify the user's question into one of these categories:
        
        1.  **greeting**: For hellos, thank you messages, or simple conversational exchanges.
        2.  **info_retrieval**: For any question that asks for specific information, facts, or data from the documents.
        
        Conversation History:
        {history}
        
        Current Question: {question}
        
        Classify this question."""
    )
    
    chain = prompt | llm.with_structured_output(QueryClassifier)
    response = await chain.ainvoke({"history": chat_history_text, "question": state["original_question"]})
    query_type = response.query_type
    
    enhanced_logger.info(f"--- Query classified as: {query_type} ---")
    
    documents = []
    optimized_query = state["original_question"] 

    if query_type == "info_retrieval":
        query_prompt = ChatPromptTemplate.from_template(
            """Given the conversation history and the user's question about structured data, create an optimized, keyword-rich query for document retrieval.

            Conversation History:
            {history}
            
            User's Question: {question}
            
            Optimized Query for Retrieval:"""
        )
        query_chain = query_prompt | llm
        optimized_query_response = await query_chain.ainvoke({"history": chat_history_text, "question": state["original_question"]})
        optimized_query = optimized_query_response.content.strip()
        
        enhanced_logger.info(f"--- Using optimized query: '{optimized_query}' ---")
        security_filter = state.get("security_filter", "")
        documents = await retrieve_documents(optimized_query, security_filter)
    
    return {
        **state, 
        "query_type": query_type, 
        "documents": documents,
        "rewritten_question": optimized_query
    }

async def generate_info_retrieval_node(state: GraphState) -> GraphState:
    """Generate a direct answer, formatting structured data into an HTML table."""
    enhanced_logger.info("---SNOW AGENT NODE: GENERATE INFO RETRIEVAL RESPONSE---")
    
    llm = get_llm()
    question = state["original_question"]
    history_messages = state["chat_history"].messages
    chat_history_text = "\n".join([
        f"Human: {msg.content}" if isinstance(msg, HumanMessage) else f"Assistant: {msg.content}" 
        for msg in history_messages
    ])
    
    if not state.get("documents"):
        enhanced_logger.warning("---GENERATE: No documents found for info retrieval. Stating inability to answer.---")
        return {**state, "generation": "I don't have enough information in the documents to answer this question."}
    
    context = ""
    for doc in state["documents"]:
        context += f"--- Source: {doc.get('filename', 'Unknown')} ---\n{doc['text']}\n\n"
    
    
    prompt = ChatPromptTemplate.from_template(
        """
You are a professional AI assistant. Your role is to interpret structured enterprise data (from ServiceNow or similar sources) and answer user questions accurately using only the provided context.

# Objective:
From the provided context, extract and present ONLY the following primary fields:
- incident_number
- short_description (shortened/summarized if long)
- closing_notes (shortened/summarized if long)
- affected_service
- category
- root_cause

Any other fields should be included ONLY when the user explicitly asks for them.

---

# Instructions:

1. When context data appears in a structured key-value format such as:
   `columnName1 is Value1; columnName2 is Value2; ...`:

   - Parse ALL incidents into **one single HTML table**.
   - Use ONLY the allowed fields as table columns.
   - Use EXACTLY this structure (NO borders inside <td> or <th>):

     <table border="1" style="border-collapse: collapse; width: 100%;">
       <tr>
         <th>incident_number</th>
         <th>short_description</th>
         <th>closing_notes</th>
         <th>affected_service</th>
         <th>category</th>
         <th>root_cause</th>
       </tr>
       <!-- One <tr> below for EACH incident -->
       <tr>
         <td>VALUE</td>
         <td>VALUE</td>
         <td>VALUE</td>
         <td>VALUE</td>
         <td>VALUE</td>
         <td>VALUE</td>
       </tr>
     </table>

   - Do NOT create multiple tables.
   - Do NOT add border attributes to <td> or <th>; only the table may contain border styling.

   - After the full table, insert **one 
**, and then provide a **short summary paragraph** describing the incidents collectively:
     • Summaries must be brief and factual  
     • Summaries must reference only the table’s fields  
     • Do NOT invent missing information  
     • Do NOT merge unrelated incidents; summarize logically based on patterns  

   - If more than 3–5 incidents appear, display the top 3–5 (your choice) and add:
     “Other similar records exist.”

2. Shortening Rules:
   - Make short_description and closing_notes concise but meaningful.
   - If a field is missing, output “Not provided”.
   - Never guess details.

3. When data is NOT in tabular form:
   - Use <b>, <ul>, <li>, and 
 for structured output.

4. When context lacks relevant information:
   - Respond exactly with:
     "I don't have enough information in the documents to answer this question."

5. Presentation & Style:
   - Begin with a polite acknowledgment of the user's query.
   - Keep language factual, clear, and professional.
   - Ensure HTML is valid and clean.
   - Only **one** table + **one summary** is allowed.

---

# Guardrails:
- Use ONLY the provided context—no hallucination.
- Additional fields may be included ONLY upon user’s direct request.
- Do NOT mix field names.
- Do NOT change the table structure.
- Do NOT fabricate details in summaries.

---

# Variables:
Conversation History: {history}
Document Context (structured data): {context}
User Question: {question}

---

# Final Output (in HTML format):
"""
 
    )
    chain = prompt | llm
    response = await chain.ainvoke({
        "history": chat_history_text,
        "context": context,
        "question": question
    })
    enhanced_logger.info(f"Retrieved context for info retrieval question: '{question}'", extra_data={"context": context})
    return {**state, "generation": response.content.strip()}

async def generate_greeting_node(state: GraphState) -> GraphState:
    """Generate a conversational response for greetings."""
    enhanced_logger.info("---SNOW AGENT NODE: GENERATE GREETING RESPONSE---")
    llm = get_llm()
    prompt = ChatPromptTemplate.from_template(
        """You are a professional, friendly, and helpful AI assistant. The user's input is a greeting or simple conversational exchange. Please respond naturally and politely.
        User Input: {question}
        Answer:"""
    )
    chain = prompt | llm
    response = await chain.ainvoke({"question": state["original_question"]})
    return {**state, "generation": response.content.strip()}

# --- 4. The Main Function to Build and Run the Agent ---
@log_execution_time(logger_method='info')
async def generate_answer_from_question(question: str, chat_history: CustomMongoDBChatMessageHistory, security_filter: str) -> Dict[str, Any]:
    """
    Generate an answer for structured data queries.
    """
    start_time = time.time()
    
    workflow = StateGraph(GraphState)
    workflow.add_node("classify_query", classify_query_node)
    workflow.add_node("generate_greeting", generate_greeting_node)
    workflow.add_node("generate_info_retrieval", generate_info_retrieval_node)
    workflow.set_entry_point("classify_query")
    
    def route_to_generation(state):
        return "generate_greeting" if state["query_type"] == "greeting" else "generate_info_retrieval"
    
    workflow.add_conditional_edges(
        "classify_query",
        route_to_generation,
        {"generate_greeting": "generate_greeting", "generate_info_retrieval": "generate_info_retrieval"}
    )
    
    workflow.add_edge("generate_greeting", END)
    workflow.add_edge("generate_info_retrieval", END)
    
    app = workflow.compile()
    
    initial_state = GraphState(
        original_question=question, 
        rewritten_question="", 
        documents=[], 
        generation="", 
        chat_history=chat_history,
        query_type="",
        security_filter=security_filter
    )
    
    try:
        final_state = await app.ainvoke(initial_state)
        processing_time = time.time() - start_time
        
        return {
            "answer": final_state.get('generation', "I'm sorry, I encountered an error."),
            "vector_search_query": final_state.get("rewritten_question"),
            "processing_time": processing_time
        }
    except Exception as e:
        enhanced_logger.exception("An error occurred while running the Snow RAG agent.", exc_info=e)
        raise Exception(f"Failed to generate answer with Snow agent: {str(e)}")