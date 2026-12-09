
from queries.mongodb_queries import (
    get_database_statistics,
    get_sample_records
)

print("\n--- DATABASE STATISTICS ---")

statistics = get_database_statistics()

for collection, count in statistics.items():
    print(f"{collection}: {count}")


print("\n--- SAMPLE USERS ---")

users = get_sample_records("users", 3)

for user in users:
    print(user)


print("\n--- SAMPLE INCIDENTS ---")

incidents = get_sample_records("incidents", 3)

for incident in incidents:
    print(incident)
