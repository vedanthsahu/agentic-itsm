import os
import time
import json
from typing import Dict, Any, List, TypedDict, Literal
from pydantic import BaseModel, Field
from datetime import datetime


# LangChain and LangGraph Imports
from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from neo4j import GraphDatabase
from dotenv import load_dotenv


# Project-specific Imports
from utils.custom_chat_history import CustomMongoDBChatMessageHistory
from utils.llm_service import get_llm
from logger import enhanced_logger, log_execution_time
from config import config


# Load environment variables
load_dotenv()


# --- 1. Define Execution Trace Class for Stakeholders ---


class ExecutionStep:
    """Records each step in the pipeline for stakeholder transparency."""

    def __init__(self, step_name: str, step_type: str):
        self.step_name = step_name
        self.step_type = step_type  # 'classification', 'retrieval', 'generation', etc.
        self.start_time = datetime.now()
        self.end_time = None
        self.input_data = {}
        self.output_data = {}
        self.llm_input = None  # What was sent to LLM
        self.llm_output = None  # What LLM returned
        self.tokens_used = {"input": 0, "output": 0}
        self.status = "pending"  # pending, completed, failed
        self.error_message = None
        self.human_readable_summary = ""

    def complete(self):
        """Mark step as complete."""
        self.end_time = datetime.now()
        self.status = "completed"

    def fail(self, error_msg: str):
        """Mark step as failed."""
        self.end_time = datetime.now()
        self.status = "failed"
        self.error_message = error_msg

    def duration_ms(self) -> float:
        """Get duration in milliseconds."""
        if not self.end_time:
            return 0
        return (self.end_time - self.start_time).total_seconds() * 1000

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "step_name": self.step_name,
            "step_type": self.step_type,
            "status": self.status,
            "duration_ms": self.duration_ms(),
            "timestamp": self.start_time.isoformat(),
            "human_readable_summary": self.human_readable_summary,
            "input_preview": self._preview_data(self.input_data),
            "output_preview": self._preview_data(self.output_data),
            "llm_interaction": {
                "prompt_preview": self._preview_text(self.llm_input),
                "response_preview": self._preview_text(self.llm_output),
                "tokens": self.tokens_used
            },
            "error": self.error_message
        }

    @staticmethod
    def _preview_data(data: Any, max_chars: int = 500) -> Any:
        """Create preview of data for stakeholders."""
        if isinstance(data, dict):
            preview = {}
            for k, v in list(data.items())[:5]:  # Show first 5 keys
                preview[k] = ExecutionStep._preview_text(v, max_chars=100)
            return preview
        elif isinstance(data, list):
            return [ExecutionStep._preview_text(item, max_chars=100) for item in data[:3]]
        else:
            return ExecutionStep._preview_text(data, max_chars)

    @staticmethod
    def _preview_text(text: Any, max_chars: int = 500) -> str:
        """Create preview of text."""
        if not text:
            return ""
        text_str = str(text)
        if len(text_str) > max_chars:
            return text_str[:max_chars] + "..."
        return text_str


class ExecutionTrace:
    """Manages execution trace for the entire request."""

    def __init__(self, question: str):
        self.question = question
        self.trace_id = f"trace_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"
        self.steps: List[ExecutionStep] = []
        self.start_time = datetime.now()
        self.end_time = None

    def add_step(self, step_name: str, step_type: str) -> ExecutionStep:
        """Create and add a new step."""
        step = ExecutionStep(step_name, step_type)
        self.steps.append(step)
        return step

    def finalize(self):
        """Mark trace as complete."""
        self.end_time = datetime.now()

    def get_summary_for_stakeholders(self) -> str:
        """Generate human-readable summary for non-technical stakeholders."""
        summary = []
        summary.append(f"\n{'='*80}")
        summary.append(f"EXECUTION TRACE SUMMARY - Trace ID: {self.trace_id}")
        summary.append(f"{'='*80}")
        summary.append(f"\nQuestion: {self.question}")
        summary.append(f"Total Steps: {len(self.steps)}")
        summary.append(f"Total Duration: {self.get_total_duration_ms():.2f}ms")
        summary.append(f"\nSTEP-BY-STEP BREAKDOWN:")
        summary.append(f"{'-'*80}")

        for i, step in enumerate(self.steps, 1):
            summary.append(f"\n[Step {i}] {step.step_name}")
            summary.append(f"  Type: {step.step_type}")
            summary.append(f"  Status: {step.status.upper()}")
            summary.append(f"  Duration: {step.duration_ms():.2f}ms")
            if step.human_readable_summary:
                summary.append(f"  Summary: {step.human_readable_summary}")
            if step.status == "failed":
                summary.append(f"  [ERROR] {step.error_message}")
            summary.append(f"  {'-'*76}")

        summary.append(f"\n{'='*80}\n")
        return "\n".join(summary)

    def get_total_duration_ms(self) -> float:
        """Get total execution duration."""
        if not self.end_time:
            return 0
        return (self.end_time - self.start_time).total_seconds() * 1000

    def to_dict(self) -> Dict[str, Any]:
        """Convert entire trace to dictionary."""
        return {
            "trace_id": self.trace_id,
            "question": self.question,
            "total_duration_ms": self.get_total_duration_ms(),
            "steps": [step.to_dict() for step in self.steps],
            "status": "completed" if all(s.status != "failed" for s in self.steps) else "failed"
        }

    def export_json(self, filename: str = None) -> str:
        """Export trace to JSON file."""
        if not filename:
            filename = f"trace_{self.trace_id}.json"

        with open(filename, 'w') as f:
            json.dump(self.to_dict(), f, indent=2)

        return filename


# --- 2. Define State and Retriever Class ---


class QueryClassifier(BaseModel):
    """Classify the user's question into one of two categories."""
    query_type: Literal["greeting", "graph_query"] = Field(
        description="The category of the user's query."
    )


class GraphRAGState(TypedDict):
    """Represents the state of our graph for GraphRAG."""
    original_question: str
    rewritten_question: str
    generation: str
    chat_history: CustomMongoDBChatMessageHistory
    query_type: str
    # Graph-specific context
    entities: List[Dict]
    relationships: List[Dict]
    chunks: List[str]
    communities: List[str]
    # Execution trace
    trace: ExecutionTrace


class GraphRAGRetriever:
    """Manages Neo4j connection and data retrieval logic."""
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(GraphRAGRetriever, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        enhanced_logger.info("Initializing GraphRAGRetriever singleton...")
        self.NEO4J_URI = config.NEO4J_URI
        self.NEO4J_USERNAME = config.NEO4J_USERNAME
        self.NEO4J_PASSWORD = config.NEO4J_PASSWORD
        self.NEO4J_DATABASE = config.NEO4J_DATABASE

        if not all([self.NEO4J_URI, self.NEO4J_USERNAME, self.NEO4J_PASSWORD]):
            raise ValueError("Missing Neo4j credentials in configuration.")

        self.driver = GraphDatabase.driver(self.NEO4J_URI, auth=(self.NEO4J_USERNAME, self.NEO4J_PASSWORD))
        self.embeddings = OpenAIEmbeddings(model="text-embedding-3-small")

        self.top_entities = 10
        self.top_chunks = 5
        self.top_communities = 3
        self.top_relationships = 20

        self.has_vector_index = self._check_vector_index()
        enhanced_logger.info(f"GraphRAGRetriever initialized. Vector index available: {self.has_vector_index}")
        self._initialized = True

    def _check_vector_index(self):
        try:
            with self.driver.session(database=self.NEO4J_DATABASE) as session:
                result = session.run("SHOW INDEXES")
                return "entity_description_embedding" in [r["name"] for r in result]
        except Exception as e:
            enhanced_logger.error(f"Error checking Neo4j vector index: {e}",exc_info=True)
            return False

    def _execute_query(self, query: str, params: Dict[str, Any] = None) -> List[Dict]:
        with self.driver.session(database=self.NEO4J_DATABASE) as session:
            result = session.run(query, params or {})
            return [record.data() for record in result]

    async def retrieve_graph_data(self, question: str, trace: ExecutionTrace) -> Dict[str, Any]:
        """Retrieves entities, relationships, and chunks from Neo4j."""
        step = trace.add_step("Graph Data Retrieval", "retrieval")
        step.input_data = {"question": question}

        try:
            enhanced_logger.info(f"Retrieving graph data for question: '{question}'")
            query_embedding = self.embeddings.embed_query(question)
            step.human_readable_summary = "Generated embeddings from question for vector search"

            # Find relevant entities
            entity_query = """
                CALL db.index.vector.queryNodes('entity_description_embedding', $top_k, $embedding)
                YIELD node, score
                RETURN node.title AS title, node.name AS name, node.type AS type,
                       node.description AS description, node.degree AS degree, score
                ORDER BY score DESC
            """
            try:
                relevant_entities = self._execute_query(
                    entity_query, {"embedding": query_embedding, "top_k": self.top_entities}
                )
                step.human_readable_summary += f" - Found {len(relevant_entities)} relevant entities from knowledge graph"
                enhanced_logger.log_graph_entity_retrieval(question, relevant_entities)
            except Exception as e:
                relevant_entities = []
                step.human_readable_summary += " - Vector search failed, no entities retrieved"
                enhanced_logger.error(f"Entity retrieval failed: {str(e)}",exc_info=True)

            if not relevant_entities:
                step.output_data = {"entities": 0, "relationships": 0, "chunks": 0}
                step.complete()
                enhanced_logger.log_execution_step(
                    step_name="Graph Data Retrieval",
                    step_type="retrieval",
                    status="completed",
                    duration_ms=step.duration_ms(),
                    input_data=step.input_data,
                    output_data=step.output_data,
                    trace_id=trace.trace_id
                )
                return {"entities": [], "relationships": [], "chunks": [], "communities": []}

            entity_titles = [e['title'] for e in relevant_entities]

            # Get relationships
            rel_query = """
                MATCH (e1:__Entity__)-[r:RELATED]-(e2:__Entity__) WHERE e1.title IN $titles
                RETURN e1.title AS source, e2.title AS target, r.description AS description
                ORDER BY r.weight DESC LIMIT $limit
            """
            relationships = self._execute_query(rel_query, {"titles": entity_titles, "limit": self.top_relationships})
            enhanced_logger.log_graph_relationship_retrieval(entity_titles, relationships)

            # Get text chunks
            chunk_query = """
                MATCH (c:__Chunk__)-[:HAS_ENTITY]->(e:__Entity__) WHERE e.title IN $titles
                WITH c, COUNT(DISTINCT e) AS entity_count
                ORDER BY entity_count DESC LIMIT $limit
                RETURN c.text AS text
            """
            chunks = [c['text'] for c in self._execute_query(chunk_query, {"titles": entity_titles, "limit": self.top_chunks})]
            enhanced_logger.log_graph_chunk_retrieval(entity_titles, chunks)

            # Get community context
            comm_query = """
                MATCH (e:__Entity__)-[:IN_COMMUNITY]->(c:__Community__) WHERE e.title IN $titles
                RETURN DISTINCT c.summary AS summary
                LIMIT $limit
            """
            communities = [c['summary'] for c in self._execute_query(comm_query, {"titles": entity_titles, "limit": self.top_communities}) if c['summary']]
            enhanced_logger.log_graph_community_retrieval(entity_titles, communities)

            step.output_data = {
                "entities": len(relevant_entities),
                "relationships": len(relationships),
                "chunks": len(chunks),
                "communities": len(communities)
            }
            step.human_readable_summary = (
                f"Retrieved: {len(relevant_entities)} entities, "
                f"{len(relationships)} relationships, "
                f"{len(chunks)} text chunks, "
                f"{len(communities)} community summaries"
            )
            step.complete()

            enhanced_logger.log_execution_step(
                step_name="Graph Data Retrieval",
                step_type="retrieval",
                status="completed",
                duration_ms=step.duration_ms(),
                input_data=step.input_data,
                output_data=step.output_data,
                trace_id=trace.trace_id
            )

            return {
                "entities": relevant_entities,
                "relationships": relationships,
                "chunks": chunks,
                "communities": communities
            }
        except Exception as e:
            step.fail(str(e))
            enhanced_logger.log_execution_step(
                step_name="Graph Data Retrieval",
                step_type="retrieval",
                status="failed",
                duration_ms=step.duration_ms(),
                input_data=step.input_data,
                error_message=str(e),
                trace_id=trace.trace_id
            )
            enhanced_logger.exception("Error retrieving graph data", exc_info=e)
            raise


# --- 3. Define the LangGraph Nodes ---


async def classify_query_node(state: GraphRAGState) -> GraphRAGState:
    """Classifies the user's query as a greeting or a graph-related question."""
    trace = state["trace"]
    step = trace.add_step("Query Classification", "classification")
    step.input_data = {"question": state["original_question"]}

    try:
        enhanced_logger.info("---GRAPH AGENT NODE: CLASSIFY QUERY---")
        llm = get_llm()
        history = state["chat_history"].messages[-10:]
        history_text = "\n".join([f"Human: {m.content}" if isinstance(m, HumanMessage) else f"AI: {m.content}" for m in history])

        prompt = ChatPromptTemplate.from_template(
            """You are a query classifier for an AI assistant. Classify the user's question into one of these categories:

            1.  **greeting**: For hellos, thank you messages, or simple conversational exchanges.
            2.  **graph_query**: For questions that require retrieving information from a knowledge graph.

            Conversation History:
            {history}

            Current Question: {question}

            Classify this question."""
        )

        step.llm_input = f"History ({len(history)} messages) + Question: {state['original_question']}"
        chain = prompt | llm.with_structured_output(QueryClassifier)
        response = await chain.ainvoke({"history": history_text, "question": state["original_question"]})

        step.llm_output = response.query_type
        step.output_data = {"classification": response.query_type}
        step.human_readable_summary = f"Query classified as: '{response.query_type}'"
        step.complete()

        enhanced_logger.log_graph_query_classification(
            question=state["original_question"],
            query_type=response.query_type,
            session_id=getattr(state["chat_history"], "session_id", None)
        )
        
        enhanced_logger.log_execution_step(
            step_name="Query Classification",
            step_type="classification",
            status="completed",
            duration_ms=step.duration_ms(),
            input_data=step.input_data,
            output_data=step.output_data,
            llm_input=step.llm_input,
            llm_output=step.llm_output,
            trace_id=trace.trace_id
        )

        enhanced_logger.info(f"--- Query classified as: {response.query_type} ---")
        return {**state, "query_type": response.query_type}
    except Exception as e:
        step.fail(str(e))
        enhanced_logger.log_execution_step(
            step_name="Query Classification",
            step_type="classification",
            status="failed",
            duration_ms=step.duration_ms(),
            input_data=step.input_data,
            error_message=str(e),
            trace_id=trace.trace_id
        )
        enhanced_logger.exception("Error in query classification", exc_info=e)
        raise


async def rewrite_query_node(state: GraphRAGState) -> GraphRAGState:
    """Rewrites the user's question for better graph retrieval."""
    trace = state["trace"]
    step = trace.add_step("Query Rewriting", "optimization")
    step.input_data = {"original_question": state["original_question"]}

    try:
        enhanced_logger.info("---GRAPH AGENT NODE: REWRITE QUERY---")
        llm = get_llm()
        history = state["chat_history"].messages[-10:]
        history_text = "\n".join([f"Human: {m.content}" if isinstance(m, HumanMessage) else f"AI: {m.content}" for m in history])

        prompt = ChatPromptTemplate.from_template(
            """Given the conversation history and the user's question, create an optimized, keyword-rich query for vector retrieval against a knowledge graph.
            Focus on extracting key entities, concepts, and relationships from the user's question.

            Conversation History:
            {history}

            User's Question: {question}

            Optimized Query for Retrieval:"""
        )

        step.llm_input = f"Optimize for vector search: {state['original_question']}"
        chain = prompt | llm
        response = await chain.ainvoke({"history": history_text, "question": state["original_question"]})
        rewritten_question = response.content.strip()

        step.llm_output = rewritten_question
        step.output_data = {"rewritten_question": rewritten_question}
        step.human_readable_summary = f"Question optimized for knowledge graph search"
        step.complete()

        enhanced_logger.log_graph_query_rewrite(
            original_question=state["original_question"],
            rewritten_question=rewritten_question,
            session_id=getattr(state["chat_history"], "session_id", None)
        )
        
        enhanced_logger.log_execution_step(
            step_name="Query Rewriting",
            step_type="optimization",
            status="completed",
            duration_ms=step.duration_ms(),
            input_data=step.input_data,
            output_data=step.output_data,
            llm_input=step.llm_input,
            llm_output=step.llm_output,
            trace_id=trace.trace_id
        )

        enhanced_logger.info(f"--- Rewritten query: '{rewritten_question}' ---")
        return {**state, "rewritten_question": rewritten_question}
    except Exception as e:
        step.fail(str(e))
        enhanced_logger.log_execution_step(
            step_name="Query Rewriting",
            step_type="optimization",
            status="failed",
            duration_ms=step.duration_ms(),
            input_data=step.input_data,
            error_message=str(e),
            trace_id=trace.trace_id
        )
        enhanced_logger.exception("Error in query rewriting", exc_info=e)
        raise


async def retrieve_graph_data_node(state: GraphRAGState) -> GraphRAGState:
    """Retrieves data from the graph database based on the rewritten question."""
    enhanced_logger.info("---GRAPH AGENT NODE: RETRIEVE DATA---")
    retriever = GraphRAGRetriever()
    question = state["rewritten_question"]
    trace = state["trace"]

    try:
        graph_data = await retriever.retrieve_graph_data(question, trace)
        return {**state, **graph_data}
    except Exception as e:
        enhanced_logger.exception("Error in graph data retrieval", exc_info=e)
        raise


async def generate_graph_answer_node(state: GraphRAGState) -> GraphRAGState:
    """Generates a final answer using the retrieved graph context."""
    trace = state["trace"]
    step = trace.add_step("Answer Generation (Graph Data)", "generation")
    step.input_data = {
        "entities_count": len(state.get("entities", [])),
        "relationships_count": len(state.get("relationships", [])),
        "chunks_count": len(state.get("chunks", [])),
    }

    try:
        enhanced_logger.info("---GRAPH AGENT NODE: GENERATE ANSWER---")
        llm = get_llm()
        question = state["original_question"]
        history = state["chat_history"].messages
        history_text = "\n".join([f"Human: {m.content}" if isinstance(m, HumanMessage) else f"AI: {m.content}" for m in history])

        if not state.get("entities"):
            generation = "I could not find any relevant information in the knowledge graph to answer your question."
            step.output_data = {"generation": generation, "source": "no_data"}
            step.human_readable_summary = "No entities found - returning fallback message"
            step.complete()
            
            enhanced_logger.log_execution_step(
                step_name="Answer Generation (Graph Data)",
                step_type="generation",
                status="completed",
                duration_ms=step.duration_ms(),
                input_data=step.input_data,
                output_data=step.output_data,
                trace_id=trace.trace_id
            )
            
            return {**state, "generation": generation}

        # Format the context
        context_parts = []
        if state["entities"]:
            context_parts.append("<b>Relevant Entities:</b>\n<ul>" + "\n".join([f"<li><b>{e['title']}</b> ({e.get('type', 'N/A')}): {e.get('description', 'No description.')}</li>" for e in state["entities"][:5]]) + "</ul>")
        if state["relationships"]:
            context_parts.append("<b>Relevant Relationships:</b>\n<ul>" + "\n".join([f"<li>{r['source']} → {r['target']}: {r.get('description', 'No description.')}</li>" for r in state["relationships"][:5]]) + "</ul>")
        if state["chunks"]:
            context_parts.append("<b>Source Text Snippets:</b>\n" + "<br>".join([f"<p><i>\"{chunk}\"</i></p>" for chunk in state["chunks"][:2]]))
        context = "\n\n".join(context_parts)

        step.llm_input = f"Context from graph ({len(state['entities'])} entities, {len(state['relationships'])} relationships) + Question: {question}"

        prompt = ChatPromptTemplate.from_template(
            """You are an AI assistant that interprets information from a knowledge graph to answer user questions clearly, accurately, and naturally using only the provided context. 

            ---

            # Goal
            Provide a concise, factual, and easy-to-understand answer based solely on the retrieved context.

            ---

            # How to Respond
            1. **Understand & Integrate:** Combine insights from the "Relevant Entities," "Relevant Relationships," and "Source Text Snippets" into a coherent response.
            2. **Response Format (HTML):**
            - Present the answer in well-structured HTML.  
            - Focus on clarity and flow rather than strict formatting.  
            - Use simple elements like <p> and <ul>/<li> as needed to organize information naturally.
            3. **When Context Is Incomplete:**
            - If the data provided isn’t enough to answer, respond with:  
                "I don't have enough information to answer this question."

            ---

            # Writing Style
            - Write in a natural, professional tone.  
            - Keep it concise and relevant.  
            - Ensure the HTML is clean and ready for display.

            ---

            # Boundaries
            - Use only the given context.  
            - Do not infer or assume missing information.

            ---

            # Input Variables
            - Conversation History: {history}  
            - Retrieved Context: {context}  
            - User Question: {question}

            ---

            # Final Answer (in HTML)
            """
        )


        chain = prompt | llm
        response = await chain.ainvoke({"history": history_text, "context": context, "question": question})

        step.llm_output = response.content.strip()
        step.output_data = {"generation": step.llm_output}
        step.human_readable_summary = f"Answer generated using {len(state['entities'])} entities from knowledge graph"
        step.complete()

        context_summary = {
            "entities": len(state.get("entities", [])),
            "relationships": len(state.get("relationships", [])),
            "chunks": len(state.get("chunks", [])),
            "communities": len(state.get("communities", []))
        }
        
        enhanced_logger.log_graph_answer_generation(
            question=question,
            context_summary=context_summary,
            answer=step.llm_output,
            processing_time=step.duration_ms() / 1000,  # Convert to seconds
            session_id=getattr(state["chat_history"], "session_id", None)
        )
        
        enhanced_logger.log_execution_step(
            step_name="Answer Generation (Graph Data)",
            step_type="generation",
            status="completed",
            duration_ms=step.duration_ms(),
            input_data=step.input_data,
            output_data=step.output_data,
            llm_input=step.llm_input,
            llm_output=step.llm_output,
            trace_id=trace.trace_id
        )

        return {**state, "generation": step.llm_output}
    except Exception as e:
        step.fail(str(e))
        enhanced_logger.log_execution_step(
            step_name="Answer Generation (Graph Data)",
            step_type="generation",
            status="failed",
            duration_ms=step.duration_ms(),
            input_data=step.input_data,
            error_message=str(e),
            trace_id=trace.trace_id
        )
        enhanced_logger.exception("Error in answer generation", exc_info=e)
        raise


async def generate_greeting_node(state: GraphRAGState) -> GraphRAGState:
    """Generates a simple greeting response."""
    trace = state["trace"]
    step = trace.add_step("Answer Generation (Greeting)", "generation")
    step.input_data = {"query_type": "greeting"}

    try:
        enhanced_logger.info("---GRAPH AGENT NODE: GENERATE GREETING---")
        llm = get_llm()
        history = state["chat_history"].messages
        history_text = "\n".join([f"Human: {m.content}" if isinstance(m, HumanMessage) else f"AI: {m.content}" for m in history])

        step.llm_input = f"Conversation history ({len(history)} messages) + Greeting: {state['original_question']}"

        prompt = ChatPromptTemplate.from_template(
            """You are a friendly AI assistant. Respond to the user's greeting.

            Conversation History:
            {history}

            User Input:
            {question}"""
        )

        chain = prompt | llm
        response = await chain.ainvoke({"history": history_text, "question": state["original_question"]})

        step.llm_output = response.content.strip()
        step.output_data = {"generation": step.llm_output}
        step.human_readable_summary = "Greeting response generated"
        step.complete()

        enhanced_logger.log_execution_step(
            step_name="Answer Generation (Greeting)",
            step_type="generation",
            status="completed",
            duration_ms=step.duration_ms(),
            input_data=step.input_data,
            output_data=step.output_data,
            llm_input=step.llm_input,
            llm_output=step.llm_output,
            trace_id=trace.trace_id
        )

        return {**state, "generation": step.llm_output}
    except Exception as e:
        step.fail(str(e))
        enhanced_logger.log_execution_step(
            step_name="Answer Generation (Greeting)",
            step_type="generation",
            status="failed",
            duration_ms=step.duration_ms(),
            input_data=step.input_data,
            error_message=str(e),
            trace_id=trace.trace_id
        )
        enhanced_logger.exception("Error in greeting generation", exc_info=e)
        raise


# --- 4. Build and Run the LangGraph Agent ---


def route_to_retrieval(state: GraphRAGState) -> str:
    """Routes to the appropriate node after classification."""
    return "generate_greeting" if state["query_type"] == "greeting" else "rewrite_query"


# Build the graph
workflow = StateGraph(GraphRAGState)
workflow.add_node("classify_query", classify_query_node)
workflow.add_node("rewrite_query", rewrite_query_node)
workflow.add_node("retrieve_graph_data", retrieve_graph_data_node)
workflow.add_node("generate_graph_answer", generate_graph_answer_node)
workflow.add_node("generate_greeting", generate_greeting_node)

workflow.set_entry_point("classify_query")
workflow.add_conditional_edges("classify_query", route_to_retrieval, {
    "generate_greeting": "generate_greeting",
    "rewrite_query": "rewrite_query"
})
workflow.add_edge("rewrite_query", "retrieve_graph_data")
workflow.add_edge("retrieve_graph_data", "generate_graph_answer")
workflow.add_edge("generate_graph_answer", END)
workflow.add_edge("generate_greeting", END)

# Compile the graph
app = workflow.compile()


@log_execution_time(logger_method='info')
async def generate_answer_from_graph_question(question: str, chat_history: CustomMongoDBChatMessageHistory) -> Dict[str, Any]:
    """
    Generates an answer from the graph DB using a LangGraph agent.
    Returns comprehensive execution trace for stakeholder visibility.
    """
    trace = ExecutionTrace(question)

    initial_state = GraphRAGState(
        original_question=question,
        rewritten_question="",
        generation="",
        chat_history=chat_history,
        query_type="",
        entities=[],
        relationships=[],
        chunks=[],
        communities=[],
        trace=trace
    )

    try:
        final_state = await app.ainvoke(initial_state)
        trace.finalize()

        # Log stakeholder-friendly summary
        summary = trace.get_summary_for_stakeholders()
        enhanced_logger.info(summary)

        return {
            "answer": final_state.get('generation', "I'm sorry, an error occurred."),
            "vector_search_query": final_state.get("rewritten_question"),
            "entities": final_state.get("entities", []),
            "relationships": final_state.get("relationships", []),
            "chunks": final_state.get("chunks", []),
            "communities": final_state.get("communities", []),
            # Execution trace for stakeholders
            "execution_trace": trace.to_dict(),
            "execution_summary": summary,
            "trace_id": trace.trace_id
        }
    except Exception as e:
        trace.finalize()
        enhanced_logger.exception("Error in Graph RAG agent execution.", exc_info=e)
        summary = trace.get_summary_for_stakeholders()
        enhanced_logger.error(summary,exc_info=True)
        raise Exception(f"Failed to generate answer from graph: {e}")