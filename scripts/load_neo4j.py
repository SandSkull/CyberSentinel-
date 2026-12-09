
import json

from database.mongodb import (
    users_collection,
    devices_collection,
    servers_collection,
    incidents_collection
)
from database.neo4j_db import driver


def write_query(tx, query, rows):
    tx.run(query, rows=rows).consume()


def load_graph():
    # Read the existing data from MongoDB
    users = list(users_collection.find({}, {"_id": 0}))
    devices = list(devices_collection.find({}, {"_id": 0}))
    servers = list(servers_collection.find({}, {"_id": 0}))
    incidents = list(incidents_collection.find({}, {"_id": 0}))

    # Load events to identify device-server connections
    with open("imports/events.json", "r", encoding="utf-8") as file:
        events = json.load(file)

    with driver.session() as session:

        # 1. Create User nodes
        session.execute_write(write_query, """
            UNWIND $rows AS row
            MERGE (u:User {user_id: row.user_id})
            SET u.username = row.username,
                u.full_name = row.full_name,
                u.department = row.department,
                u.role = row.role
        """, users)

        # 2. Create Device nodes
        session.execute_write(write_query, """
            UNWIND $rows AS row
            MERGE (d:Device {device_id: row.device_id})
            SET d.hostname = row.hostname,
                d.device_type = row.device_type,
                d.os = row.os,
                d.ip_address = row.ip_address
        """, devices)

        # 3. Create Server nodes
        session.execute_write(write_query, """
            UNWIND $rows AS row
            MERGE (s:Server {server_id: row.server_id})
            SET s.hostname = row.hostname,
                s.ip_address = row.ip_address,
                s.service = row.service,
                s.criticality = row.criticality
        """, servers)

        # 4. Create Incident nodes
        session.execute_write(write_query, """
            UNWIND $rows AS row
            MERGE (i:Incident {incident_id: row.incident_id})
            SET i.title = row.title,
                i.incident_type = row.incident_type,
                i.severity = row.severity,
                i.status = row.status,
                i.description = row.description
        """, incidents)

        # 5. Connect users to their devices
        session.execute_write(write_query, """
            UNWIND $rows AS row
            MATCH (u:User {user_id: row.user_id})
            MATCH (d:Device {device_id: row.device_id})
            MERGE (u)-[:OWNS]->(d)
        """, [
            {"user_id": d["user_id"], "device_id": d["device_id"]}
            for d in devices
            if d.get("user_id") and d.get("device_id")
        ])

        # 6. Connect devices to servers using event history
        connections = list({
            (e["device_id"], e["server_id"])
            for e in events
            if e.get("device_id") and e.get("server_id")
        })

        session.execute_write(write_query, """
            UNWIND $rows AS row
            MATCH (d:Device {device_id: row[0]})
            MATCH (s:Server {server_id: row[1]})
            MERGE (d)-[:CONNECTS_TO]->(s)
        """, [list(pair) for pair in connections])

        # 7. Connect incidents to users, devices and servers
        valid_incidents = [
            i for i in incidents
            if i.get("user_id") and i.get("device_id") and i.get("server_id")
        ]

        session.execute_write(write_query, """
            UNWIND $rows AS row
            MATCH (u:User {user_id: row.user_id})
            MATCH (d:Device {device_id: row.device_id})
            MATCH (i:Incident {incident_id: row.incident_id})
            MATCH (s:Server {server_id: row.server_id})
            MERGE (u)-[:INVOLVED_IN]->(i)
            MERGE (d)-[:INVOLVED_IN]->(i)
            MERGE (i)-[:AFFECTS]->(s)
        """, valid_incidents)

    print("Neo4j graph loaded successfully!")
    print("Users:", len(users))
    print("Devices:", len(devices))
    print("Servers:", len(servers))
    print("Incidents:", len(incidents))
    print("Device-server connections:", len(connections))


if __name__ == "__main__":
    try:
        load_graph()
    finally:
        driver.close()
