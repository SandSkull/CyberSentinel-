
import json
from pathlib import Path

from database.mongodb import db


# Project folders
PROJECT_ROOT = Path(__file__).resolve().parent.parent
IMPORTS_DIR = PROJECT_ROOT / "imports"


# Files and their unique identifiers
DATASETS = {
    "users": ("users.json", "user_id"),
    "devices": ("devices.json", "device_id"),
    "servers": ("servers.json", "server_id"),
    "incidents": ("incidents.json", "incident_id")
}


def import_data(collection_name, filename, id_field):

    file_path = IMPORTS_DIR / filename

    # Read the JSON file
    with open(file_path, "r", encoding="utf-8") as file:
        records = json.load(file)

    collection = db[collection_name]

    # Prevent duplicate identifiers
    collection.create_index(id_field, unique=True)

    for record in records:

        record_id = record[id_field]

        # Insert new records or update existing ones
        collection.update_one(
            {id_field: record_id},
            {"$set": record},
            upsert=True
        )

    print(f"{collection_name}: {len(records)} records imported")


def main():

    print("Connecting to MongoDB...")

    db.command("ping")

    print("Connection successful!\n")

    for collection_name, (filename, id_field) in DATASETS.items():

        import_data(collection_name, filename, id_field)

    print("\nMongoDB import completed!")


if __name__ == "__main__":
    main()
