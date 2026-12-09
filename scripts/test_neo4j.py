from database.neo4j_db import driver, test_connection

try:
    test_connection()
finally:
    driver.close()