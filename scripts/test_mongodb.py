
from queries.mongodb_queries import (
    insert_record,
    get_record,
    update_record,
    delete_record,
    count_records
)

# Test user
user = {
    "user_id": "USR001",
    "username": "sami",
    "email": "sami@company.com",
    "department": "IT",
    "role": "admin",
    "status": "active"
}

# CREATE
print("\n--- CREATE ---")
insert_record("users", user)
print("User inserted successfully!")

# READ
print("\n--- READ ---")
result = get_record("users", "USR001")
print(result)

# UPDATE
print("\n--- UPDATE ---")
update_record(
    "users",
    "USR001",
    {"status": "inactive"}
)
print("User updated successfully!")

# READ AGAIN
print("\n--- CHECK UPDATE ---")
print(get_record("users", "USR001"))

# COUNT
print("\n--- COUNT ---")
print("Total users:", count_records("users"))

# DELETE
print("\n--- DELETE ---")
delete_record("users", "USR001")
print("User deleted successfully!")

# CHECK DELETION
print("\n--- CHECK DELETION ---")
print(get_record("users", "USR001"))

