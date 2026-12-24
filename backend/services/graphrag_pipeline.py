import os
from pathlib import Path
import pandas as pd
import re
import subprocess
import sys
from fastapi import HTTPException
from dotenv import load_dotenv
import shutil

# For embeddings
from langchain_openai import OpenAIEmbeddings

load_dotenv()

# Paths
SCRAPE_DIR = "./graphdatabase/inputs"
OUTPUT_DIR = "./graphdatabase/output"
GRAPHRAG_ROOT = "./graphdatabase"  # folder containing graphrag_config.yaml

# Neo4j Config
NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")

# Import scraper
from services.web_scraping import scrape_website

# ----------------------------- Helper: Clear Output -----------------------------
def clear_output_dir():
    """Delete everything in output folder before new indexing"""
    out_path = Path(OUTPUT_DIR)
    if out_path.exists():
        shutil.rmtree(out_path)
        print(f"→ Cleared old output folder: {OUTPUT_DIR}")
    out_path.mkdir(parents=True, exist_ok=True)

# ----------------------------- Neo4j Manager -----------------------------
class Neo4jGraphRAGManager:
    def __init__(self, uri, username, password, database="neo4j"):
        from neo4j import GraphDatabase
        self.driver = GraphDatabase.driver(uri, auth=(username, password))
        self.database = database

    def close(self):
        self.driver.close()

    def clear_database(self):
        """Clear all nodes and relationships"""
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
        constraints = [
            ("entity_title", "CREATE CONSTRAINT entity_title IF NOT EXISTS FOR (e:__Entity__) REQUIRE e.title IS UNIQUE"),
            ("chunk_id", "CREATE CONSTRAINT chunk_id IF NOT EXISTS FOR (c:__Chunk__) REQUIRE c.id IS UNIQUE"),
            ("community_id", "CREATE CONSTRAINT community_id IF NOT EXISTS FOR (c:__Community__) REQUIRE c.id IS UNIQUE"),
            ("document_filename", "CREATE CONSTRAINT document_filename IF NOT EXISTS FOR (d:Document) REQUIRE d.filename IS UNIQUE"),
        ]
        with self.driver.session(database=self.database) as session:
            for name, constraint in constraints:
                try:
                    session.run(constraint)
                except Exception:
                    pass

    def import_entities_with_embeddings(self, entities_df):
        embeddings_model = OpenAIEmbeddings(model="text-embedding-3-small")
        with self.driver.session(database=self.database) as session:
            for idx, row in entities_df.iterrows():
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

    def import_relationships(self, relationships_df):
        with self.driver.session(database=self.database) as session:
            for idx, row in relationships_df.iterrows():
                source_title, target_title = str(row.get('source', '')), str(row.get('target', ''))
                try:
                    session.run("""
                        MATCH (source:__Entity__ {title: $source_title}), (target:__Entity__ {title: $target_title})
                        MERGE (source)-[r:RELATED]->(target)
                        SET r.id = $id, r.description = $description, r.weight = $weight
                    """,
                    id=str(row.get('id', '')), source_title=source_title, target_title=target_title,
                    description=str(row.get('description', '')), weight=float(row.get('weight', 1.0)))
                except Exception:
                    pass

    def import_text_units(self, text_units_df, document_map):
        with self.driver.session(database=self.database) as session:
            for idx, row in text_units_df.iterrows():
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

    def import_communities(self, communities_df):
        with self.driver.session(database=self.database) as session:
            for idx, row in communities_df.iterrows():
                community_id = str(row.get('id', row.get('community', '')))
                session.run("""
                    MERGE (c:__Community__ {id: $id})
                    SET c.title = $title, c.level = $level, c.summary = $summary, c.full_content = $full_content
                """, id=community_id, title=str(row.get('title', '')),
                     level=int(row.get('level', 0)), summary=str(row.get('summary', '')),
                     full_content=str(row.get('full_content', '')))

    def link_entities_to_communities(self, communities_df, entities_df):
        index_to_id_map = {idx: row['id'] for idx, row in entities_df.iterrows()}
        with self.driver.session(database=self.database) as session:
            for idx, row in communities_df.iterrows():
                community_id = str(row.get('id', ''))
                findings = row.get('findings', [])
                for finding in findings:
                    if isinstance(finding, dict):
                        explanation = finding.get('explanation', '')
                        entity_matches = re.findall(r'Entities\s*\(([^)]+)\)', explanation)
                        for match in entity_matches:
                            for entity_index in [int(e.strip()) for e in match.split(',')]:
                                entity_uuid = index_to_id_map.get(entity_index)
                                if entity_uuid:
                                    try:
                                        session.run("""
                                            MATCH (e:__Entity__ {id: $entity_id}), (c:__Community__ {id: $community_id})
                                            MERGE (e)-[:IN_COMMUNITY]->(c)
                                        """, entity_id=entity_uuid, community_id=community_id)
                                    except Exception:
                                        pass

    def create_vector_index(self):
        with self.driver.session(database=self.database) as session:
            try:
                session.run("""
                    CREATE VECTOR INDEX entity_description_embedding IF NOT EXISTS
                    FOR (e:__Entity__) ON (e.description_embedding)
                    OPTIONS {indexConfig: {`vector.dimensions`: 1536, `vector.similarity_function`: 'cosine'}}
                """)
            except Exception:
                pass

# ----------------------------- GraphRAG Indexing -----------------------------
def run_graphrag_indexing():
    """Run GraphRAG indexing using subprocess (CLI)"""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "graphrag", "index", "--root", GRAPHRAG_ROOT],
            check=True,
            capture_output=True,
            text=True
        )
        if result.stdout:
            print(result.stdout)
        if result.stderr:
            print("Warnings/Errors:", result.stderr)
        print("✓ GraphRAG indexing completed successfully!")
        return True
    except subprocess.CalledProcessError as e:
        print("✗ GraphRAG indexing failed:\n", e.stderr)
        return False
    except FileNotFoundError:
        print("✗ GraphRAG not found! Make sure it’s installed (`pip install graphrag`).")
        return False

# ----------------------------- Load GraphRAG Output ----------------------
def load_graphrag_output():
    output_path = Path(OUTPUT_DIR)
    if not output_path.exists():
        return None, None

    document_map = {}
    doc_file = output_path / "documents.parquet"
    if doc_file.exists():
        df = pd.read_parquet(doc_file)
        document_map = {row['id']: Path(row['title']).name for idx, row in df.iterrows()}
    else:
        return None, None

    data = {}
    for key, filename in {
        "entities": "entities.parquet",
        "relationships": "relationships.parquet",
        "text_units": "text_units.parquet",
        "communities": "community_reports.parquet",
    }.items():
        file_path = output_path / filename
        if file_path.exists():
            data[key] = pd.read_parquet(file_path)

    return data, document_map


# ----------------------------- Full Service Function -----------------------------

def process_url_and_update_graph(url: str):

    """

    Complete pipeline:

    1. Scrape website

    2. Run GraphRAG indexing

    3. Load GraphRAG output

    4. Clear Neo4j

    5. Import data into Neo4j

    6. Delete output folder (cleanup)

    """



    print("\n" + "=" * 80)

    print(f"🚀 Starting GraphRAG pipeline for URL: {url}")

    print("=" * 80)



    # 1. Scrape

    print("\nSTEP 1: Scraping website...")

    scraped_files = scrape_website(url, output_dir=SCRAPE_DIR)

    if not scraped_files:

        raise HTTPException(status_code=400, detail="No content scraped from the provided URL.")

    print(f"✓ Scraped and saved {len(scraped_files)} files to {SCRAPE_DIR}")



    # 2. Run GraphRAG indexing (don’t clear before)

    print("\nSTEP 2: Running GraphRAG indexing...")

    if not run_graphrag_indexing():

        raise HTTPException(status_code=500, detail="GraphRAG indexing failed.")

    print("✓ GraphRAG indexing complete!")



    # 3. Load GraphRAG output

    print("\nSTEP 3: Loading GraphRAG output...")

    data, document_map = load_graphrag_output()

    if not data or not document_map:

        raise HTTPException(status_code=500, detail="Failed to load GraphRAG output.")

    print("✓ GraphRAG output loaded successfully.")



    # 4. Push to Neo4j

    print("\nSTEP 4: Updating Neo4j graph...")

    manager = Neo4jGraphRAGManager(NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE)

    try:

        manager.clear_database()  # clear Neo4j before inserting

        manager.create_constraints()

        if "entities" in data:

            manager.import_entities_with_embeddings(data["entities"])

        if "relationships" in data:

            manager.import_relationships(data["relationships"])

        if "text_units" in data:

            manager.import_text_units(data["text_units"], document_map)

        if "communities" in data:

            manager.import_communities(data["communities"])

            manager.link_entities_to_communities(data["communities"], data["entities"])

        manager.create_vector_index()

        print("✅ Graph updated successfully in Neo4j!")

    finally:

        manager.close()



    # 5. Delete output folder after completion

    print("\nSTEP 5: Cleaning up output folder...")

    clear_output_dir()

    print("🧹 Old output deleted successfully!")



    return {

        "status": "success",

        "message": "Graph updated successfully and output cleaned.",

        "scraped_files": scraped_files,

    }

