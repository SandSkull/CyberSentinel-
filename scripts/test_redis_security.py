
from database.redis_db import redis_client

from queries.redis_queries import (
    record_failed_login,
    get_failed_logins,
    calculate_risk_score,
    create_security_alert,
    get_security_alert
)


user_id = "USR_TEST_001"

# Clean previous test data
redis_client.delete(
    f"failed_logins:{user_id}",
    f"risk_score:{user_id}",
    f"alert:{user_id}"
)

print("\n--- SIMULATING FAILED LOGINS ---")

for i in range(3):
    record_failed_login(user_id)
    print(f"Failed login attempt: {i + 1}")


attempts = get_failed_logins(user_id)

print("\n--- RISK CALCULATION ---")

score = calculate_risk_score(user_id)

print("User:", user_id)
print("Failed attempts:", attempts)
print("Risk score:", score)


print("\n--- SECURITY ALERT ---")

if score >= 60:
    create_security_alert(user_id, attempts, score)

    alert = get_security_alert(user_id)

    print("Alert generated:")
    print(alert)
else:
    print("No alert generated")
