
from database.mongodb import client
from database.redis_db import redis_client

# Test MongoDB
try:
    client.admin.command("ping")
    print("MongoDB: Connected successfully!")
except Exception as e:
    print("MongoDB error:", e)

# Test Redis
try:
    redis_client.set("test_key", "CyberSentinel")
    result = redis_client.get("test_key")

    print("Redis: Connected successfully!")
    print("Redis test value:", result)

except Exception as e:
    print("Redis error:", e)

# Close connections
client.close()
redis_client.close()
