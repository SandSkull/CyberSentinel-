
from database.neo4j_db import driver


def get_user_incidents(user_id):

    query = """
    MATCH (u:User {user_id: $user_id})-[:INVOLVED_IN]->(i:Incident)
    OPTIONAL MATCH (i)-[:AFFECTS]->(s:Server)

    RETURN
        u.username AS username,
        i.incident_id AS incident_id,
        i.title AS title,
        i.severity AS severity,
        i.status AS status,
        s.hostname AS affected_server

    ORDER BY i.severity
    """

    with driver.session() as session:
        results = session.run(query, user_id=user_id)
        return [record.data() for record in results]


def get_user_server_access(user_id):

    query = """
    MATCH (u:User {user_id: $user_id})-[:OWNS]->(d:Device)
          -[:CONNECTS_TO]->(s:Server)

    RETURN DISTINCT
        u.username AS username,
        d.device_id AS device,
        d.hostname AS device_name,
        s.server_id AS server,
        s.hostname AS server_name,
        s.service AS service

    ORDER BY server_name
    """

    with driver.session() as session:
        results = session.run(query, user_id=user_id)
        return [record.data() for record in results]


if __name__ == "__main__":
    try:
        user_id = input("Enter user ID (example: USR001): ")

        results = get_user_server_access(user_id)

        print("\n--- USER SERVER ACCESS ---")

        if not results:
            print("No server connections found for this user.")
        else:
            for item in results:
                print(item)

            print("\nTotal connections:", len(results))
        print("\n--- USER SECURITY INCIDENTS ---")

        incidents = get_user_incidents(user_id)

        if not incidents:
            print("No incidents found for this user.")
        else:
            for incident in incidents:
                print(incident)

            print("\nTotal incidents:", len(incidents))

    finally:
        driver.close()

