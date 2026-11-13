"""
Script to clear Neo4j database
"""

import os
from neo4j import GraphDatabase
from dotenv import load_dotenv

load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE")


def clear_database():
    """Clear all data from Neo4j database"""
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD))
    
    try:
        with driver.session(database=NEO4J_DATABASE) as session:
            # Get count before deletion
            result = session.run("MATCH (n) RETURN count(n) AS count")
            count_before = result.single()['count']
            
            print(f"Nodes in database: {count_before}")
            
            if count_before == 0:
                print("Database is already empty.")
                return
            
            confirm = input(f"Are you sure you want to delete all {count_before} nodes? (yes/no): ")
            
            if confirm.lower() == 'yes':
                print("Deleting all nodes and relationships...")
                session.run("MATCH (n) DETACH DELETE n")
                print("✓ Database cleared successfully!")
            else:
                print("Operation cancelled.")
    
    except Exception as e:
        print(f"Error: {e}")
    finally:
        driver.close()


if __name__ == "__main__":
    clear_database()
