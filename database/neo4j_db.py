from neo4j import GraphDatabase
URI = "bolt://127.0.0.1:7687"
USERNAME = "neo4j"
PASSWORD = "cybersentinel123"

driver = GraphDatabase.driver(
    URI,
    auth=(USERNAME, PASSWORD)
)

def test_connection():
    driver.verify_connectivity()
    print("Neo4j connected successfully!")

def close_connection():
    driver.close()