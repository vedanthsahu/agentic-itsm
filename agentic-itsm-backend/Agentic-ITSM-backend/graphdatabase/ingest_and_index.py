"""
GraphRAG Indexing and Neo4j Ingestion Script (FINAL CORRECTED VERSION)
This script indexes documents with GraphRAG and stores results in Neo4j,
linking chunks to their source document by reading the 'title' column from documents.parquet.
"""

import os
import subprocess
import pandas as pd
from neo4j import GraphDatabase
from dotenv import load_dotenv
import json
from pathlib import Path
import sys
import re

# Load environment variables
load_dotenv()

# Neo4j Configuration
NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE")

# GraphRAG Configuration
GRAPHRAG_ROOT = "."
OUTPUT_DIR = "./output"


class Neo4jGraphRAGManager:
    """Manages GraphRAG data in Neo4j database"""
    
    def __init__(self, uri, username, password, database="neo4j"):
        print(f"→ Connecting to Neo4j at {uri}...")
        self.driver = GraphDatabase.driver(uri, auth=(username, password))
        self.database = database
        print("✓ Connected to Neo4j successfully")
        
    def close(self):
        self.driver.close()
        print("✓ Neo4j connection closed")
        
    def clear_database(self):
        """Clear all nodes and relationships from the database"""
        with self.driver.session(database=self.database) as session:
            result = session.run("MATCH (n) RETURN count(n) AS count")
            count = result.single()['count']
            
            if count > 0:
                print(f"→ Clearing {count} existing nodes from Neo4j...")
                session.run("MATCH (n) DETACH DELETE n")
                print("✓ Database cleared successfully")
            else:
                print("→ Database is already empty")
            
    def create_constraints(self):
        """Create constraints and indexes for better performance"""
        print("→ Creating constraints and indexes...")
        with self.driver.session(database=self.database) as session:
            constraints = [
                ("entity_title", "CREATE CONSTRAINT entity_title IF NOT EXISTS FOR (e:__Entity__) REQUIRE e.title IS UNIQUE"),
                ("chunk_id", "CREATE CONSTRAINT chunk_id IF NOT EXISTS FOR (c:__Chunk__) REQUIRE c.id IS UNIQUE"),
                ("community_id", "CREATE CONSTRAINT community_id IF NOT EXISTS FOR (c:__Community__) REQUIRE c.id IS UNIQUE"),
                ("document_filename", "CREATE CONSTRAINT document_filename IF NOT EXISTS FOR (d:Document) REQUIRE d.filename IS UNIQUE"),
            ]
            
            for name, constraint in constraints:
                try:
                    session.run(constraint)
                    print(f"  ✓ Created constraint: {name}")
                except Exception as e:
                    print(f"  ⚠ Constraint {name} may already exist.")
                    
    def import_entities_with_embeddings(self, entities_df):
        """Import entities and generate embeddings"""
        print(f"→ Importing {len(entities_df)} entities with embeddings...")
        from langchain_openai import OpenAIEmbeddings
        embeddings_model = OpenAIEmbeddings(model="text-embedding-3-small")
        with self.driver.session(database=self.database) as session:
            for idx, row in entities_df.iterrows():
                if idx % 50 == 0 and idx > 0: print(f"  Processed {idx}/{len(entities_df)} entities...")
                entity_title = str(row.get('title', row.get('name', '')))
                description = str(row.get('description', ''))
                embedding = embeddings_model.embed_query(description) if description and len(description) > 10 else None
                session.run("""
                    MERGE (e:__Entity__ {title: $title})
                    SET e.id = $id, e.name = $title, e.type = $type, e.description = $description,
                        e.description_embedding = $embedding, e.text_unit_ids = $text_unit_ids,
                        e.degree = $degree, e.frequency = $frequency
                """, 
                id=str(row.get('id', '')), title=entity_title, type=str(row.get('type', '')),
                description=description, embedding=embedding,
                text_unit_ids=[str(x) for x in row.get('text_unit_ids', [])],
                degree=int(row.get('degree', 0)), frequency=int(row.get('frequency', 0)))
        print(f"✓ Imported {len(entities_df)} entities with embeddings")

    def import_relationships(self, relationships_df):
        """Import relationships from GraphRAG output"""
        print(f"→ Importing {len(relationships_df)} relationships...")
        successful, failed = 0, 0
        with self.driver.session(database=self.database) as session:
            for idx, row in relationships_df.iterrows():
                source_title, target_title = str(row.get('source', '')), str(row.get('target', ''))
                try:
                    result = session.run("""
                        MATCH (source:__Entity__ {title: $source_title}), (target:__Entity__ {title: $target_title})
                        MERGE (source)-[r:RELATED]->(target)
                        SET r.id = $id, r.description = $description, r.weight = $weight
                        RETURN r
                    """, id=str(row.get('id', '')), source_title=source_title, target_title=target_title,
                    description=str(row.get('description', '')), weight=float(row.get('weight', 1.0)))
                    if result.single(): successful += 1
                    else: failed += 1
                except Exception: failed += 1
        print(f"✓ Imported {successful}/{len(relationships_df)} relationships ({failed} failed)")
        
    def import_text_units(self, text_units_df, document_map):
        """Import text chunks, create Document nodes, and link them."""
        print(f"→ Importing {len(text_units_df)} text units and linking to source documents...")
        with self.driver.session(database=self.database) as session:
            for idx, row in text_units_df.iterrows():
                if idx % 50 == 0 and idx > 0: print(f"  Processed {idx}/{len(text_units_df)} text units...")
                chunk_id = str(row.get('id', row.get('chunk_id', '')))
                session.run("MERGE (c:__Chunk__ {id: $id}) SET c.text = $text, c.n_tokens = $n_tokens",
                    id=chunk_id, text=str(row.get('text', '')), n_tokens=int(row.get('n_tokens', 0)))
                
                document_ids = row.get('document_ids', [])
                for doc_id in document_ids:
                    filename = document_map.get(doc_id)
                    if filename:
                        session.run("""
                            MATCH (c:__Chunk__ {id: $chunk_id})
                            MERGE (d:Document {filename: $filename})
                            MERGE (c)-[:PART_OF]->(d)
                        """, chunk_id=chunk_id, filename=filename)

                entity_ids = row.get('entity_ids', [])
                for entity_id in entity_ids:
                    try:
                        session.run("""
                            MATCH (c:__Chunk__ {id: $chunk_id}), (e:__Entity__ {id: $entity_id})
                            MERGE (c)-[:HAS_ENTITY]->(e)
                        """, chunk_id=chunk_id, entity_id=str(entity_id))
                    except Exception: pass
        print(f"✓ Imported {len(text_units_df)} text units successfully")
        
    def import_communities(self, communities_df):
        """Import community reports"""
        print(f"→ Importing {len(communities_df)} communities...")
        with self.driver.session(database=self.database) as session:
            for idx, row in communities_df.iterrows():
                community_id = str(row.get('id', row.get('community', '')))
                session.run("""
                    MERGE (c:__Community__ {id: $id})
                    SET c.title = $title, c.level = $level, c.summary = $summary, c.full_content = $full_content
                """, id=community_id, title=str(row.get('title', '')),
                level=int(row.get('level', 0)), summary=str(row.get('summary', '')),
                full_content=str(row.get('full_content', '')))
        print(f"✓ Imported {len(communities_df)} communities successfully")

    def link_entities_to_communities(self, communities_df, entities_df):
        """Link entities to their communities based on community reports"""
        print(f"→ Linking entities to communities...")
        
        # Create mapping from entity index to UUID
        index_to_id_map = {idx: row['id'] for idx, row in entities_df.iterrows()}
        print(f"  Created index-to-UUID mapping for {len(index_to_id_map)} entities")
        
        successful = 0
        failed = 0
        out_of_range = 0
        
        with self.driver.session(database=self.database) as session:
            for idx, row in communities_df.iterrows():
                community_id = str(row.get('id', ''))
                
                try:
                    findings = row.get('findings', [])
                    if hasattr(findings, 'tolist'):
                        findings = findings.tolist()
                    
                    entity_indices = set()
                    for finding in findings:
                        if isinstance(finding, dict):
                            explanation = finding.get('explanation', '')
                            # Extract indices from pattern: [Data: Entities (0, 1, 2)]
                            entity_matches = re.findall(r'Entities\s*\(([^)]+)\)', explanation)
                            for match in entity_matches:
                                try:
                                    indices = [int(eid.strip()) for eid in match.split(',')]
                                    entity_indices.update(indices)
                                except ValueError:
                                    # Skip if indices are not integers (shouldn't happen)
                                    pass
                    
                    # Convert indices to UUIDs and link to community
                    for entity_index in entity_indices:
                        try:
                            # Check if index exists in mapping
                            if entity_index not in index_to_id_map:
                                out_of_range += 1
                                continue
                            
                            entity_uuid = index_to_id_map[entity_index]
                            
                            # Create the relationship in Neo4j
                            result = session.run("""
                                MATCH (e:__Entity__ {id: $entity_id}), (c:__Community__ {id: $community_id})
                                MERGE (e)-[:IN_COMMUNITY]->(c)
                                RETURN e.title AS entity_name
                            """, entity_id=entity_uuid, community_id=community_id)
                            
                            record = result.single()
                            if record:
                                successful += 1
                            else:
                                failed += 1
                                
                        except Exception as e:
                            failed += 1
                            
                except Exception as e:
                    print(f"  ⚠ Error processing community {community_id}: {e}")
                    failed += 1
        
        print(f"✓ Created {successful} entity-community links")
        if failed > 0:
            print(f"  ({failed} failed to create)")
        if out_of_range > 0:
            print(f"  ({out_of_range} indices out of range - likely data inconsistency)")


        
    def create_vector_index(self):
        """Create vector index for entity embeddings"""
        print("→ Creating vector index for embeddings...")
        with self.driver.session(database=self.database) as session:
            try:
                session.run("""
                    CREATE VECTOR INDEX entity_description_embedding IF NOT EXISTS
                    FOR (e:__Entity__) ON (e.description_embedding)
                    OPTIONS {indexConfig: {`vector.dimensions`: 1536, `vector.similarity_function`: 'cosine'}}
                """)
                print("✓ Vector index created successfully")
            except Exception as e:
                print(f"⚠ Vector index may already exist: {e}")

def run_graphrag_indexing():
    """Run GraphRAG indexing pipeline"""
    print("\n" + "="*60 + "\nSTEP 1: Running GraphRAG Indexing\n" + "="*60)
    if not Path(".env").exists():
        print("\n✗ .env file not found! Please create it with your OPENAI_API_KEY.")
        return False
    print("→ Starting GraphRAG indexing pipeline... This may take several minutes.\n")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "graphrag", "index", "--root", GRAPHRAG_ROOT],
            check=True, capture_output=True, text=True)
        if result.stdout: print(result.stdout)
        if result.stderr: print("Warnings/Errors:", result.stderr)
        print("\n✓ GraphRAG indexing completed successfully!")
        return True
    except subprocess.CalledProcessError as e:
        print(f"\n✗ Error during indexing!\nExit code: {e.returncode}\nError details:\n{e.stderr}")
        return False
    except FileNotFoundError:
        print("\n✗ GraphRAG not found! Is it installed? (`uv pip install graphrag`)")
        return False

def load_graphrag_output():
    """FINAL CORRECTED VERSION: Load map from 'title' column in documents.parquet."""
    print("\n" + "="*60 + "\nSTEP 2: Loading GraphRAG Output\n" + "="*60)
    
    output_path = Path(OUTPUT_DIR)
    if not output_path.exists():
        print(f"✗ Output directory {OUTPUT_DIR} does not exist!")
        return None, None
    
    document_map = {}
    doc_parquet_file = output_path / "documents.parquet"
    if doc_parquet_file.exists():
        doc_df = pd.read_parquet(doc_parquet_file)
        # CORRECTED: Use 'title' column based on direct inspection of the parquet file.
        document_map = {row['id']: Path(row['title']).name for idx, row in doc_df.iterrows()}
        print(f"  ✓ Loaded document map from documents.parquet for {len(document_map)} files.")
    else:
        print(f"  ⚠ CRITICAL: {doc_parquet_file} not found! Cannot link chunks to filenames.")
        return None, None

    data = {}
    files_to_load = {
        'entities': 'entities.parquet', 'relationships': 'relationships.parquet',
        'text_units': 'text_units.parquet', 'communities': 'community_reports.parquet',
    }
    
    for key, filename in files_to_load.items():
        filepath = output_path / filename
        if filepath.exists():
            data[key] = pd.read_parquet(filepath)
            print(f"  ✓ Loaded {filename}: {len(data[key])} records")
        else:
            print(f"  ⚠ Warning: {filename} not found!")
    
    return data, document_map

def main():
    """Main execution function"""
    print("\n" + "="*70 + "\n" + " "*15 + "GraphRAG + Neo4j Pipeline" + "\n" + "="*70)
    
    inputs_path = Path("inputs")
    if not inputs_path.exists() or not any(inputs_path.glob("*.txt")):
        print("\n✗ 'inputs' folder is empty or missing. Please add text files and run again.")
        return
    
    doc_parquet_exists = (Path(OUTPUT_DIR) / "documents.parquet").exists()
    if Path(OUTPUT_DIR).exists() and doc_parquet_exists:
        reindex = input(f"\n→ Existing output detected in '{OUTPUT_DIR}'. Run indexing again? (yes/no): ").lower()
        if reindex == 'yes':
            if not run_graphrag_indexing(): return
    else:
        if not doc_parquet_exists:
            print("\n→ Critical 'documents.parquet' is missing. Forcing a re-index.")
        if not run_graphrag_indexing(): return

    data, document_map = load_graphrag_output()
    if not data or not document_map:
        print("\n✗ Failed to load GraphRAG output or document map.")
        return
    
    print("\n" + "="*60 + "\nSTEP 3: Importing to Neo4j\n" + "="*60)    
    
    manager = Neo4jGraphRAGManager(NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE)
    
    try:
        if input("\n→ Clear existing Neo4j data? (yes/no): ").lower() == 'yes':
            manager.clear_database()
        
        print(); manager.create_constraints(); print()
        if 'entities' in data: manager.import_entities_with_embeddings(data['entities']); print()
        if 'relationships' in data: manager.import_relationships(data['relationships']); print()
        if 'text_units' in data: manager.import_text_units(data['text_units'], document_map); print()
        if 'communities' in data: manager.import_communities(data['communities']); print()
        if 'communities' in data: manager.link_entities_to_communities(data['communities'], data['entities']); print()
        manager.create_vector_index()
        
        print("\n" + "="*70 + "\n" + " "*20 + "✓ IMPORT COMPLETE!" + "\n" + "="*70)
        print("\nYou can now query the graph with your application.")
        
    except Exception as e:
        print(f"\n✗ An unexpected error occurred during import: {e}")
        import traceback
        traceback.print_exc()
    finally:
        manager.close()

if __name__ == "__main__":
    main()