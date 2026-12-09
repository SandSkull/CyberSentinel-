
from queries.mongodb_queries import (
    get_incidents_by_severity,
    get_unresolved_incidents,
    get_devices_by_user,
    count_incidents_by_severity
)


print("\n--- HIGH SEVERITY INCIDENTS ---")

incidents = get_incidents_by_severity("high")

for incident in incidents:
    print(incident["incident_id"], "-", incident["title"])


print("\n--- UNRESOLVED INCIDENTS ---")

incidents = get_unresolved_incidents()

for incident in incidents:
    print(incident["incident_id"], "-", incident["status"])


print("\n--- DEVICES OF USER USR005 ---")

devices = get_devices_by_user("USR005")

for device in devices:
    print(device)


print("\n--- INCIDENTS BY SEVERITY ---")

statistics = count_incidents_by_severity()

for item in statistics:
    print(item["_id"], ":", item["total"])
