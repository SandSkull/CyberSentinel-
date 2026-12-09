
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


# Get the total number of records in every collection
def get_database_statistics():

    statistics = {}

    for collection_name, collection in collections.items():
        statistics[collection_name] = collection.count_documents({})

    return statistics


# Get the most recent or first records for inspection
def get_sample_records(collection_name, limit=5):

    collection = collections[collection_name]

    return list(
        collection.find({}, {"_id": 0}).limit(limit)
    )


# 1. FIND INCIDENTS BY SEVERITY
def get_incidents_by_severity(severity):

    return list(
        collections["incidents"].find(
            {"severity": severity},
            {"_id": 0}
        )
    )


# 2. FIND UNRESOLVED INCIDENTS
def get_unresolved_incidents():

    return list(
        collections["incidents"].find(
            {"status": {"$nin": ["resolved", "closed"]}},
            {"_id": 0}
        )
    )


# 3. FIND DEVICES BELONGING TO A USER
def get_devices_by_user(user_id):

    return list(
        collections["devices"].find(
            {"user_id": user_id},
            {"_id": 0}
        )
    )


# 4. COUNT INCIDENTS BY SEVERITY
def count_incidents_by_severity():

    pipeline = [
        {
            "$group": {
                "_id": "$severity",
                "total": {"$sum": 1}
            }
        }
    ]

    return list(collections["incidents"].aggregate(pipeline))
