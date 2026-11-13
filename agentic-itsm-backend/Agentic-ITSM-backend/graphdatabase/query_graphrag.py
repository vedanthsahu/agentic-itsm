"""
GraphRAG Query Script with Neo4j Backend - WITH VECTOR SEARCH
Supports both local and global search methods
"""

import os
from typing import Dict, Any, List
from neo4j import GraphDatabase
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

# Load environment variables
load_dotenv()

# Neo4j Configuration
NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")


class GraphRAGRetriever:
    """GraphRAG retrieval implementation using Neo4j with vector search"""
    
    def __init__(self, uri, username, password, database="neo4j"):
        self.driver = GraphDatabase.driver(uri, auth=(username, password))
        self.database = database
        self.embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
        self.llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
        
        # Retrieval parameters
        self.top_entities = 10
        self.top_chunks = 5
        self.top_communities = 3
        self.top_relationships = 20
        
        # Check if vector index exists
        self.has_vector_index = self._check_vector_index()
        
    def _check_vector_index(self):
        """Check if vector index exists"""
        try:
            with self.driver.session(database=self.database) as session:
                result = session.run("SHOW INDEXES")
                indexes = [record["name"] for record in result]
                return "entity_description_embedding" in indexes
        except:
            return False
        
    def close(self):
        self.driver.close()
        
    def _execute_query(self, query: str, params: Dict[str, Any] = None) -> List[Dict]:
        """Execute a Cypher query and return results"""
        with self.driver.session(database=self.database) as session:
            result = session.run(query, params or {})
            return [record.data() for record in result]
    
    def local_search(self, question: str) -> Dict[str, Any]:
        """
        Local search retrieval method with vector search
        """
        print(f"\n{'='*60}")
        print("LOCAL SEARCH")
        print(f"{'='*60}")
        print(f"Question: {question}\n")
        
        # Generate question embedding
        print("→ Generating question embedding...")
        query_embedding = self.embeddings.embed_query(question)
        
        # Step 1: Find relevant entities using vector similarity
        print("→ Finding relevant entities (vector search)...")
        
        if self.has_vector_index:
            # Try vector search
            entity_query = """
                CALL db.index.vector.queryNodes('entity_description_embedding', $top_k, $embedding)
                YIELD node, score
                WHERE node.description IS NOT NULL
                RETURN node.title AS title, 
                       node.name AS name, 
                       node.type AS type,
                       node.description AS description,
                       node.degree AS degree,
                       score
                ORDER BY score DESC
            """
            
            try:
                relevant_entities = self._execute_query(
                    entity_query, 
                    {"embedding": query_embedding, "top_k": self.top_entities}
                )
                print(f"✓ Found {len(relevant_entities)} entities via vector search")
            except Exception as e:
                print(f"⚠ Vector search failed: {e}")
                print("  Falling back to keyword search...")
                relevant_entities = self._fallback_keyword_search(question)
        else:
            print("⚠ No vector index found, using keyword search...")
            relevant_entities = self._fallback_keyword_search(question)
        
        if not relevant_entities:
            return {
                "answer": "No relevant entities found for this question.",
                "chunks": [],
                "entities": [],
                "relationships": []
            }
        
        entity_titles = [e['title'] for e in relevant_entities]
        
        # Step 2: Get relationships for these entities
        print("→ Retrieving relationships...")
        rel_query = """
        MATCH (e1:__Entity__)-[r:RELATED]-(e2:__Entity__)
        WHERE e1.title IN $entity_titles
        RETURN e1.title AS source,
               e2.title AS target,
               r.description AS description,
               r.weight AS weight
        ORDER BY r.weight DESC
        LIMIT $limit
        """
        
        relationships = self._execute_query(rel_query, {
            "entity_titles": entity_titles,
            "limit": self.top_relationships
        })
        
        print(f"✓ Found {len(relationships)} relationships")
        
        # Step 3: Get text chunks mentioning these entities
        print("→ Retrieving relevant text chunks...")
        chunk_query = """
        MATCH (c:__Chunk__)-[:HAS_ENTITY]->(e:__Entity__)
        WHERE e.title IN $entity_titles
        WITH c, COUNT(DISTINCT e) AS entity_count
        ORDER BY entity_count DESC
        LIMIT $limit
        RETURN c.text AS text, entity_count
        """
        
        chunk_results = self._execute_query(chunk_query, {
            "entity_titles": entity_titles,
            "limit": self.top_chunks
        })
        
        chunks = [c['text'] for c in chunk_results]
        print(f"✓ Found {len(chunks)} relevant chunks")
        
        # Step 4: Get community context
        print("→ Retrieving community context...")
        comm_query = """
        MATCH (e:__Entity__)-[:IN_COMMUNITY]->(c:__Community__)
        WHERE e.title IN $entity_titles
        RETURN DISTINCT c.summary AS summary, c.title AS title
        LIMIT $limit
        """
        
        community_results = self._execute_query(comm_query, {
            "entity_titles": entity_titles,
            "limit": self.top_communities
        })
        
        communities = [c['summary'] for c in community_results if c['summary']]
        print(f"✓ Found {len(communities)} community summaries")
        
        # Step 5: Format context and generate answer
        print("→ Generating answer...\n")
        context = self._format_context(relevant_entities, relationships, chunks, communities)
        answer = self._generate_answer(question, context)
        
        return {
            "answer": answer,
            "chunks": chunks,
            "entities": [e['title'] for e in relevant_entities],
            "relationships": relationships,
            "communities": communities
        }
    
    def _fallback_keyword_search(self, question: str) -> List[Dict]:
        """Fallback to keyword search if vector search fails"""
        keywords = question.lower().split()
        
        entity_query = """
        MATCH (e:__Entity__)
        WHERE toLower(e.title) CONTAINS $keyword 
           OR toLower(e.description) CONTAINS $keyword
           OR toLower(e.name) CONTAINS $keyword
        RETURN e.title AS title, 
               e.name AS name, 
               e.type AS type,
               e.description AS description,
               e.degree AS degree
        ORDER BY e.degree DESC
        LIMIT $limit
        """
        
        relevant_entities = []
        seen_titles = set()
        
        for keyword in keywords[:5]:
            if len(keyword) > 3:
                results = self._execute_query(entity_query, {"keyword": keyword, "limit": 5})
                for entity in results:
                    if entity['title'] not in seen_titles:
                        relevant_entities.append(entity)
                        seen_titles.add(entity['title'])
        
        if not relevant_entities:
            # Last resort - get most connected entities
            broad_query = """
            MATCH (e:__Entity__)
            RETURN e.title AS title, 
                   e.name AS name, 
                   e.type AS type,
                   e.description AS description,
                   e.degree AS degree
            ORDER BY e.degree DESC
            LIMIT $limit
            """
            relevant_entities = self._execute_query(broad_query, {"limit": self.top_entities})
        
        return relevant_entities
    
    def _format_context(self, entities, relationships, chunks, communities):
        """Format retrieved context for LLM"""
        context_parts = []
        
        # Add entity descriptions
        if entities:
            entity_descriptions = [f"**{e['title']}** ({e['type']}): {e['description']}" 
                                  for e in entities if e.get('description')]
            if entity_descriptions:
                context_parts.append("# Entities:\n" + "\n\n".join(entity_descriptions[:5]))
        
        # Add relationships
        if relationships:
            rel_descriptions = [f"{r['source']} → {r['target']}: {r['description']}" 
                               for r in relationships if r.get('description')]
            if rel_descriptions:
                context_parts.append("# Relationships:\n" + "\n\n".join(rel_descriptions[:10]))
        
        # Add text chunks
        if chunks:
            context_parts.append("# Source Text:\n" + "\n\n".join(chunks[:3]))
        
        # Add community context
        if communities:
            context_parts.append("# Community Context:\n" + "\n\n".join(communities[:2]))
        
        return "\n\n".join(context_parts)
    
    def global_search(self, question: str, community_level: int = 1) -> Dict[str, Any]:
        """Global search using community summaries"""
        print(f"\n{'='*60}")
        print("GLOBAL SEARCH")
        print(f"{'='*60}")
        print(f"Question: {question}")
        print(f"Community Level: {community_level}\n")
        
        print(f"→ Retrieving community reports (level {community_level})...")
        communities_query = """
            MATCH (c:__Community__)
            WHERE c.level = $level
            RETURN c.title AS title, 
                   c.summary AS summary, 
                   c.full_content AS full_content,
                   c.rank AS rank
            ORDER BY c.rank DESC
        """
        
        communities = self._execute_query(communities_query, {"level": community_level})
        
        if not communities:
            return {
                "answer": f"No communities found at level {community_level}.",
                "communities": []
            }
        
        print(f"✓ Found {len(communities)} communities")
        print("→ Generating intermediate answers (Map phase)...")
        
        map_prompt = ChatPromptTemplate.from_template("""
You are an AI assistant helping to answer questions based on a community report.

# Community Report:
{context}

# User Question:
{question}

Based on the community report above, provide relevant information that helps answer the user's question.
If the report doesn't contain relevant information, respond with "NOT RELEVANT".

Answer:
        """)
        
        map_chain = map_prompt | self.llm | StrOutputParser()
        
        intermediate_answers = []
        for i, community in enumerate(communities, 1):
            context = community.get('full_content') or community.get('summary', '')
            try:
                answer = map_chain.invoke({"context": context, "question": question})
                if answer.strip() and answer.strip() != "NOT RELEVANT":
                    intermediate_answers.append(answer)
                    print(f"  Processed community {i}/{len(communities)}")
            except Exception as e:
                print(f"  Error processing community {i}: {e}")
        
        print(f"✓ Generated {len(intermediate_answers)} intermediate answers")
        print("→ Generating final answer (Reduce phase)...\n")
        
        reduce_prompt = ChatPromptTemplate.from_template("""
You are an AI assistant synthesizing multiple pieces of information to answer a question.

# User Question:
{question}

# Collected Information:
{intermediate_answers}

Based on all the information above, provide a comprehensive and well-structured answer to the user's question.

Answer:
        """)
        
        reduce_chain = reduce_prompt | self.llm | StrOutputParser()
        final_answer = reduce_chain.invoke({
            "question": question,
            "intermediate_answers": "\n\n---\n\n".join(intermediate_answers)
        })
        
        return {
            "answer": final_answer,
            "communities": [c.get('title', 'Untitled') for c in communities],
            "num_communities_used": len(intermediate_answers)
        }
    
    def _generate_answer(self, question: str, context: str) -> str:
        """Generate final answer using LLM"""
        prompt = ChatPromptTemplate.from_template("""
You are an AI assistant helping to answer questions based on retrieved context from a knowledge graph.

# Context:
{context}

# User Question:
{question}

Based on the context provided above, answer the user's question comprehensively.
Use specific details from the context.

Answer:
        """)
        
        chain = prompt | self.llm | StrOutputParser()
        return chain.invoke({"context": context, "question": question})


def print_results(results: Dict[str, Any], search_type: str):
    """Print search results"""
    print(f"{'='*60}")
    print(f"{search_type.upper()} SEARCH RESULTS")
    print(f"{'='*60}\n")
    
    print("ANSWER:")
    print("-" * 60)
    print(results['answer'])
    print()
    
    if search_type == "local":
        print("\nRETRIEVED ENTITIES:")
        print("-" * 60)
        entities = results.get('entities', [])
        if entities:
            for entity in entities[:10]:
                print(f"  • {entity}")
        else:
            print("  None")
        
        print("\n\nRETRIEVED CHUNKS:")
        print("-" * 60)
        chunks = results.get('chunks', [])
        if chunks:
            for i, chunk in enumerate(chunks[:3], 1):
                print(f"\n[Chunk {i}]")
                print(chunk[:300] + "..." if len(chunk) > 300 else chunk)
        else:
            print("  None")
        
    elif search_type == "global":
        print("\nCOMMUNITIES USED:")
        print("-" * 60)
        print(f"Total communities processed: {len(results.get('communities', []))}")
        print(f"Communities with relevant info: {results.get('num_communities_used', 0)}")
    
    print("\n" + "="*60 + "\n")


def main():
    """Main execution function"""
    print("\n" + "="*60)
    print("GraphRAG Query Interface (Vector Search Enabled)")
    print("="*60 + "\n")
    
    retriever = GraphRAGRetriever(NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE)
    
    if retriever.has_vector_index:
        print("✓ Vector search is enabled")
    else:
        print("⚠ Vector search not available, will use keyword matching")
    
    try:
        while True:
            print("\nQuery Options:")
            print("1. Local Search (specific, entity-focused queries)")
            print("2. Global Search (broad, thematic queries)")
            print("3. Exit")
            
            choice = input("\nSelect option (1-3): ").strip()
            
            if choice == '3':
                print("Goodbye!")
                break
            
            if choice not in ['1', '2']:
                print("Invalid choice. Please try again.")
                continue
            
            question = input("\nEnter your question: ").strip()
            
            if not question:
                print("Question cannot be empty.")
                continue
            
            if choice == '1':
                results = retriever.local_search(question)
                print_results(results, "local")
            
            elif choice == '2':
                level = input("Enter community level (default 1): ").strip()
                level = int(level) if level.isdigit() else 1
                results = retriever.global_search(question, community_level=level)
                print_results(results, "global")
    
    except KeyboardInterrupt:
        print("\n\nInterrupted by user.")
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
    finally:
        retriever.close()


if __name__ == "__main__":
    main()
