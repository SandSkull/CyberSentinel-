
from database.mongodb import db

# Select our collections
collections = {
    "users": db["users"],
    "devices": db["devices"],
    "servers": db["servers"],
    "incidents": db["incidents"]
}

# Common ID field for each collection
id_fields = {
    "users": "user_id",
    "devices": "device_id",
    "servers": "server_id",
    "incidents": "incident_id"
}


# 1. CREATE
def insert_record(collection_name, data):
    collection = collections[collection_name]
    result = collection.insert_one(data)
    return result.inserted_id


# 2. READ
def get_record(collection_name, record_id):
    collection = collections[collection_name]
    id_field = id_fields[collection_name]

    return collection.find_one(
        {id_field: record_id},
        {"_id": 0}
    )


# Read all records
def get_all_records(collection_name):
    collection = collections[collection_name]

    return list(collection.find({}, {"_id": 0}))


# 3. UPDATE
def update_record(collection_name, record_id, new_data):
    collection = collections[collection_name]
    id_field = id_fields[collection_name]

    result = collection.update_one(
        {id_field: record_id},
        {"$set": new_data}
    )

    return result.modified_count


# 4. DELETE
def delete_record(collection_name, record_id):
    collection = collections[collection_name]
    id_field = id_fields[collection_name]

    result = collection.delete_one(
        {id_field: record_id}
    )

    return result.deleted_count


# Count records
def count_records(collection_name):
    return collections[collection_name].count_documents({})
