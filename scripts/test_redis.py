
from queries.redis_queries import (
    create_session,
    get_session,
    delete_session,
    record_failed_login,
    get_failed_logins,
    set_risk_score,
    get_risk_score
)

user_id = "USR001"

# TEST SESSION
print("\n--- SESSION ---")
create_session(user_id, "SESSION001")
print("Session:", get_session(user_id))

# TEST FAILED LOGINS
print("\n--- FAILED LOGINS ---")
record_failed_login(user_id)
record_failed_login(user_id)
record_failed_login(user_id)
print("Failed attempts:", get_failed_logins(user_id))

# TEST RISK SCORE
print("\n--- RISK SCORE ---")
set_risk_score(user_id, 85)
print("Risk score:", get_risk_score(user_id))

# TEST DELETE SESSION
print("\n--- DELETE SESSION ---")
delete_session(user_id)
print("Session after deletion:", get_session(user_id))
