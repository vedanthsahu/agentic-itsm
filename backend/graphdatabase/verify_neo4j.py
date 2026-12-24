"""
Verify Neo4j database contents
"""

import os
from neo4j import GraphDatabase
from dotenv import load_dotenv

load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")


def verify_database():
    """Verify what's in the Neo4j database"""
    
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD))
    
    print("\n" + "="*70)
    print("Neo4j Database Verification")
    print("="*70 + "\n")
    
    try:
        with driver.session(database=NEO4J_DATABASE) as session:
            
            # 1. Check all node labels
            print("→ Checking node labels...")
            result = session.run("CALL db.labels()")
            labels = [record["label"] for record in result]
            print(f"  Found {len(labels)} node labels: {labels}\n")
            
            # 2. Count nodes by label
            print("→ Counting nodes by label...")
            for label in labels:
                result = session.run(f"MATCH (n:`{label}`) RETURN count(n) AS count")
                count = result.single()["count"]
                print(f"  {label}: {count} nodes")
            print()
            
            # 3. Check relationship types
            print("→ Checking relationship types...")
            result = session.run("CALL db.relationshipTypes()")
            rel_types = [record["relationshipType"] for record in result]
            print(f"  Found {len(rel_types)} relationship types: {rel_types}\n")
            
            # 4. Count relationships by type
            print("→ Counting relationships by type...")
            for rel_type in rel_types:
                result = session.run(f"MATCH ()-[r:`{rel_type}`]->() RETURN count(r) AS count")
                count = result.single()["count"]
                print(f"  {rel_type}: {count} relationships")
            print()
            
            # 5. Sample some entities
            print("→ Sample entities (first 10)...")
            result = session.run("""
                MATCH (e:__Entity__)
                RETURN e.id AS id, e.name AS name, e.type AS type, e.description AS description
                LIMIT 10
            """)
            
            entities = [record.data() for record in result]
            if entities:
                for i, entity in enumerate(entities, 1):
                    print(f"\n  Entity {i}:")
                    print(f"    ID: {entity['id']}")
                    print(f"    Name: {entity['name']}")
                    print(f"    Type: {entity['type']}")
                    print(f"    Description: {entity['description'][:100]}..." if entity['description'] else "    Description: None")
            else:
                print("  ✗ No entities found!")
            print()
            
            # 6. Sample some relationships
            print("→ Sample relationships (first 5)...")
            result = session.run("""
                MATCH (e1:__Entity__)-[r:RELATED]->(e2:__Entity__)
                RETURN e1.name AS source, r.description AS relationship, e2.name AS target
                LIMIT 5
            """)
            
            relationships = [record.data() for record in result]
            if relationships:
                for i, rel in enumerate(relationships, 1):
                    print(f"\n  Relationship {i}:")
                    print(f"    {rel['source']} --[{rel['relationship'][:80]}...]--> {rel['target']}")
            else:
                print("  ✗ No relationships found!")
            print()
            
            # 7. Check text chunks
            print("→ Sample text chunks (first 3)...")
            result = session.run("""
                MATCH (c:__Chunk__)
                RETURN c.id AS id, c.text AS text, c.n_tokens AS n_tokens
                LIMIT 3
            """)
            
            chunks = [record.data() for record in result]
            if chunks:
                for i, chunk in enumerate(chunks, 1):
                    print(f"\n  Chunk {i}:")
                    print(f"    ID: {chunk['id']}")
                    print(f"    Tokens: {chunk['n_tokens']}")
                    print(f"    Text: {chunk['text'][:150]}...")
            else:
                print("  ✗ No chunks found!")
            print()
            
            # 8. Check communities
            print("→ Sample communities (first 3)...")
            result = session.run("""
                MATCH (c:__Community__)
                RETURN c.id AS id, c.title AS title, c.level AS level, c.summary AS summary
                LIMIT 3
            """)
            
            communities = [record.data() for record in result]
            if communities:
                for i, comm in enumerate(communities, 1):
                    print(f"\n  Community {i}:")
                    print(f"    ID: {comm['id']}")
                    print(f"    Title: {comm['title']}")
                    print(f"    Level: {comm['level']}")
                    print(f"    Summary: {comm['summary'][:150]}..." if comm['summary'] else "    Summary: None")
            else:
                print("  ✗ No communities found!")
            print()
            
            # 9. Check chunk-entity connections
            print("→ Checking chunk-entity connections...")
            result = session.run("""
                MATCH (c:__Chunk__)-[r:HAS_ENTITY]->(e:__Entity__)
                RETURN count(r) AS count
            """)
            count = result.single()["count"]
            print(f"  Found {count} chunk-entity connections\n")
            
            # 10. Check entity-community connections
            print("→ Checking entity-community connections...")
            result = session.run("""
                MATCH (e:__Entity__)-[r:IN_COMMUNITY]->(c:__Community__)
                RETURN count(r) AS count
            """)
            count = result.single()["count"]
            print(f"  Found {count} entity-community connections\n")
            
            # 11. Overall summary
            print("="*70)
            print("Summary")
            print("="*70)
            
            result = session.run("MATCH (n) RETURN count(n) AS total_nodes")
            total_nodes = result.single()["total_nodes"]
            
            result = session.run("MATCH ()-[r]->() RETURN count(r) AS total_rels")
            total_rels = result.single()["total_rels"]
            
            print(f"Total Nodes: {total_nodes}")
            print(f"Total Relationships: {total_rels}")
            
            if total_nodes == 0:
                print("\n⚠ WARNING: Database is empty!")
                print("   The import may have failed.")
            elif total_nodes < 100:
                print(f"\n⚠ WARNING: Only {total_nodes} nodes found.")
                print("   This seems low. Check if import completed successfully.")
            else:
                print("\n✓ Database appears to have data!")
            
            print("="*70 + "\n")
            
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        driver.close()


if __name__ == "__main__":
    verify_database()
