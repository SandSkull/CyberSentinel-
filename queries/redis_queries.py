
from database.redis_db import redis_client


# 1. STORE A USER SESSION
def create_session(user_id, session_id):
    key = f"session:{user_id}"

    redis_client.setex(
        key,
        3600,
        session_id
    )


# 2. GET A USER SESSION
def get_session(user_id):
    key = f"session:{user_id}"
    return redis_client.get(key)


# 3. DELETE A USER SESSION
def delete_session(user_id):
    key = f"session:{user_id}"
    return redis_client.delete(key)


# 4. COUNT FAILED LOGIN ATTEMPTS
def record_failed_login(user_id):
    key = f"failed_logins:{user_id}"

    attempts = redis_client.incr(key)

    if attempts == 1:
        redis_client.expire(key, 900)

    return attempts


# 5. GET FAILED LOGIN ATTEMPTS
def get_failed_logins(user_id):
    key = f"failed_logins:{user_id}"
    return int(redis_client.get(key) or 0)


# 6. STORE A USER RISK SCORE
def set_risk_score(user_id, score):
    key = f"risk_score:{user_id}"
    redis_client.setex(key, 3600, score)


# 7. GET A USER RISK SCORE
def get_risk_score(user_id):
    key = f"risk_score:{user_id}"
    score = redis_client.get(key)

    return float(score) if score is not None else None


# 8. CALCULATE AND STORE A RISK SCORE
def calculate_risk_score(user_id):

    attempts = get_failed_logins(user_id)

    # Each failed attempt adds 20 points
    score = min(attempts * 20, 100)

    set_risk_score(user_id, score)

    return score


# 9. CREATE A SECURITY ALERT
def create_security_alert(user_id, attempts, risk_score):

    key = f"alert:{user_id}"

    redis_client.hset(
        key,
        mapping={
            "user_id": user_id,
            "failed_attempts": attempts,
            "risk_score": risk_score,
            "message": "Suspicious login activity detected"
        }
    )

    # Keep the alert for 24 hours
    redis_client.expire(key, 86400)


# 10. GET A SECURITY ALERT
def get_security_alert(user_id):

    key = f"alert:{user_id}"

    return redis_client.hgetall(key)


# 11. RESET FAILED LOGIN ATTEMPTS
def reset_failed_logins(user_id):

    key = f"failed_logins:{user_id}"

    return redis_client.delete(key)
