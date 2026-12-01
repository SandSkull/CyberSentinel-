
from pymongo import MongoClient

# Connect to MongoDB
client = MongoClient("mongodb://localhost:27017/")

# Select our database
db = client["cybersentinel"]

# Define collections
users_collection = db["users"]
devices_collection = db["devices"]
servers_collection = db["servers"]
incidents_collection = db["incidents"]

print("MongoDB connection configured!")
