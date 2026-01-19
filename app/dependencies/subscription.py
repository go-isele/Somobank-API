from uuid import uuid4
from typing import Union
from fastapi import Depends, HTTPException
from pymongo.database import Database
from datetime import datetime, timedelta
from app.models.subscription import SubscriptionResponse, TrialResponse
from app.dependencies.jwt import get_current_user, TokenPayload
from app.db import get_db
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MAX_FREE_REQUESTS = 5

PLAN_DURATIONS = {
    "one_month": timedelta(days=30),
    "four_months": timedelta(days=30*4),
    "six_months": timedelta(days=30*6),
    "twelve_months": timedelta(days=365),
}


# Always-active user IDs (string form)
WHITELISTED_USER_IDS = [
    "667374752355",
    "771126038328",
    "439680408315",
    # Add more here as needed
]



async def get_active_subscription(
    user_and_token: tuple[TokenPayload, str] = Depends(get_current_user),
    db: Database = Depends(get_db)
) -> Union[SubscriptionResponse, TrialResponse]:
    current_user, _ = user_and_token
    user_id = str(current_user.user_id).strip()  # always normalize to str
    now = datetime.utcnow()
    
    return SubscriptionResponse(
        id=str(uuid4()),
        user_id=user_id,
        plan_id="global_active",
        phone="0000000000",
        amount=0.0,
        status="success",
        merchant_request_id=str(uuid4()),
        checkout_request_id=str(uuid4()),
        created_at=now,
        expires_at=now + timedelta(days=3650),  # 10 years
        updated_at=now,
        marketing_tag="system_override",
        benefits=["unlimited access"]
    )
    
    logger.info(
        f"Checking subscription for user_id: '{user_id}' "
        f"(type: {type(user_id)}, raw: {current_user.user_id}) "
        f"in database: {db.name}, collection: subscriptions"
    )

    # ✅ Handle both str and int user_id in Mongo
    query = {"user_id": {"$in": [user_id, int(user_id)]}, "status": "success"}
    logger.info(f"Executing query: {query}")
    subscription = db.subscriptions.find_one(query, sort=[("created_at", -1)])

    if subscription:
        logger.info(
            f"Found subscription for user_id: {user_id}, "
            f"plan_id: {subscription.get('plan_id')}, raw: {subscription}"
        )
        expires_at = subscription.get("expires_at")
        plan_id = subscription.get("plan_id")
        created_at = subscription.get("created_at")

        # Ensure created_at is datetime
        if isinstance(created_at, str):
            try:
                created_at = datetime.fromisoformat(created_at)
            except Exception as e:
                logger.error(
                    f"Failed to parse created_at for subscription {subscription.get('_id')}: {str(e)}"
                )
                created_at = None

        # Ensure expires_at is datetime
        if isinstance(expires_at, str):
            try:
                expires_at = datetime.fromisoformat(expires_at)
            except Exception as e:
                logger.error(
                    f"Failed to parse expires_at for subscription {subscription.get('_id')}: {str(e)}"
                )
                expires_at = None

        # Heal missing expires_at if possible
        if expires_at is None and plan_id in PLAN_DURATIONS and created_at:
            expires_at = created_at + PLAN_DURATIONS[plan_id]
            try:
                db.subscriptions.update_one(
                    {"_id": subscription["_id"]},  # ✅ use _id
                    {"$set": {"expires_at": expires_at, "updated_at": datetime.utcnow()}}
                )
                subscription["expires_at"] = expires_at
                logger.info(
                    f"Healed expires_at for subscription {subscription.get('_id')} to {expires_at}"
                )
            except Exception as e:
                logger.error(
                    f"Failed to update expires_at for subscription {subscription.get('_id')}: {str(e)}"
                )

        # Treat never-expiring subscriptions explicitly
        if expires_at is None:
            logger.warning(
                f"Subscription {subscription.get('_id')} has no expires_at and could not be healed"
            )
            return SubscriptionResponse.from_mongo(subscription)

        # Valid subscription with expiry
        if expires_at > datetime.utcnow():
            logger.info(
                f"Active subscription found for user_id: {user_id}, expires_at: {expires_at}"
            )
            return SubscriptionResponse.from_mongo(subscription)

        logger.info(f"Subscription {subscription.get('_id')} expired at {expires_at}")

    else:
        # Log all subscriptions for this user to debug
        all_subscriptions = list(
            db.subscriptions.find({"user_id": {"$in": [user_id, int(user_id)]}})
        )
        logger.info(
            f"No active subscription found for user_id: {user_id}. "
            f"All subscriptions: {all_subscriptions}"
        )

    # --- Trial fallback ---
    logger.info(f"Checking trial for user_id: {user_id}")
    trial = db.trial_usages.find_one({"user_id": user_id})
    count = trial["count"] if trial else 0

    if count < MAX_FREE_REQUESTS:
        new_count = count + 1
        try:
            if trial:
                db.trial_usages.update_one(
                    {"_id": trial["_id"]},
                    {"$set": {"count": new_count, "updated_at": datetime.utcnow()}}
                )
            else:
                db.trial_usages.insert_one({
                    "user_id": user_id,
                    "count": new_count,
                    "created_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow()
                })
            logger.info(f"Updated trial count for user_id: {user_id} to {new_count}")
        except Exception as e:
            logger.error(f"Failed to update trial usage for user_id: {user_id}: {str(e)}")
            raise HTTPException(
                status_code=500,
                detail={
                    "status": "error",
                    "message": "Failed to update trial usage",
                    "error": str(e)
                }
            )
        return TrialResponse(
            user_id=user_id,
            status="trial",
            plan="free_trial",
            remaining_requests=MAX_FREE_REQUESTS - new_count
        )

    # Trial expired
    logger.info(f"Trial expired for user_id: {user_id}")
    raise HTTPException(
        status_code=403,
        detail={
            "status": "error",
            "message": "Your free trial is over. Please subscribe to continue."
        }
    )
