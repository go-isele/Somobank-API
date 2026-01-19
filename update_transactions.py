import logging
from datetime import datetime, timedelta, timezone
from pymongo import MongoClient

# Mongo connection
client = MongoClient("mongodb://localhost:27017")
db = client["somoai"]

# Plan durations (days) + benefits
PLANS = {
    "one_month": {"duration_days": 30, "benefits": [
        "Full Access to Premium Features",
        "Unlimited Lesson Plan Generations",
        "Unlimited Exam & Quiz Creation",
        "Priority Support"
    ]},
    "four_months": {"duration_days": 120, "benefits": [
        "Full Access to Premium Features",
        "Unlimited Lesson Plan Generations",
        "Unlimited Exam & Quiz Creation",
        "Priority Support"
    ]},
    "six_months": {"duration_days": 180, "benefits": [
        "Full Access to Premium Features",
        "Unlimited Lesson Plan Generations",
        "Unlimited Exam & Quiz Creation",
        "Priority Support"
    ]},
    "twelve_months": {"duration_days": 365, "benefits": [
        "Full Access to Premium Features",
        "Unlimited Lesson Plan Generations",
        "Unlimited Exam & Quiz Creation",
        "Priority Support"
    ]}
}

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def migrate_subscriptions():
    now = datetime.now(timezone.utc)

    # Find subscriptions that are either active OR broken (expires_at=null)
    query = {
        "status": "success",
        "$or": [
            {"expires_at": None},
            {"expires_at": {"$gt": now}}
        ]
    }

    subs = list(db.subscriptions.find(query))
    if not subs:
        logger.info("No subscriptions found for migration.")
        return {"status": "empty"}

    for sub in subs:
        plan_id = sub.get("plan_id")
        plan = PLANS.get(plan_id)

        if not plan:
            logger.warning(f"Unknown plan_id {plan_id} for subscription {sub['_id']}")
            continue

        # Case 1: expires_at is missing (null) → recalc from created_at
        if sub.get("expires_at") is None:
            created_at = sub.get("created_at")
            if not created_at:
                logger.error(f"Missing created_at for subscription {sub['_id']}")
                continue

            # Ensure created_at is datetime
            if isinstance(created_at, str):
                created_at = datetime.fromisoformat(created_at)

            new_expiry = created_at + timedelta(days=plan["duration_days"])

            db.subscriptions.update_one(
                {"_id": sub["_id"]},
                {"$set": {
                    "expires_at": new_expiry,
                    "benefits": plan["benefits"],
                    "updated_at": now
                }}
            )

            logger.info(
                f"Fixed missing expires_at for {sub['_id']} (user {sub['user_id']}) → new expiry {new_expiry}"
            )

        # Case 2: expires_at is valid → extend if needed
        else:
            new_expiry = sub["expires_at"] + timedelta(days=plan["duration_days"])
            db.subscriptions.update_one(
                {"_id": sub["_id"]},
                {"$set": {
                    "expires_at": new_expiry,
                    "benefits": plan["benefits"],
                    "updated_at": now
                }}
            )
            logger.info(
                f"Extended subscription {sub['_id']} (user {sub['user_id']}) → new expiry {new_expiry}"
            )

    return {"status": "success", "migrated_count": len(subs)}


if __name__ == "__main__":
    result = migrate_subscriptions()
    logger.info(f"Migration result: {result}")
    print(result)
