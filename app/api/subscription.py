from typing import Union, List
from fastapi import APIRouter, Depends, HTTPException, Body
from pymongo.database import Database
from datetime import datetime, timedelta
from bson import ObjectId
from app.models.subscription import SubscriptionRequest, SubscriptionResponse, SubscriptionPlanResponse, UpdateSubscriptionRequest, TrialResponse
from app.dependencies.jwt import get_current_user, TokenPayload
from app.dependencies.subscription import get_active_subscription
from app.services.subscription import initiate_stk_push, process_callback, get_available_plans
from app.config import Settings, settings
from app.db import get_db
import logging


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/subscriptions",
    tags=["Subscriptions"],
    responses={404: {"description": "Not found"}}
)

def get_settings():
    return settings

@router.get("/plans", response_model=List[SubscriptionPlanResponse])
async def get_subscription_plans():
    try:
        plans = get_available_plans()
        return plans
    except Exception as e:
        logger.error(f"Error retrieving subscription plans: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to retrieve subscription plans",
                "error": str(e)
            }
        )

@router.post("/create")
async def create_subscription(
    request: SubscriptionRequest,
    user_and_token: tuple[TokenPayload, str] = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    db: Database = Depends(get_db)
):
    try:
        current_user, _ = user_and_token
        result = initiate_stk_push(
            phone=request.phone,
            amount=request.amount,
            plan_id=request.plan_id,
            user_id=current_user.user_id,
            settings=settings,
            db=db
        )
        return {
            "status": "success",
            "message": "Subscription STK Push initiated successfully",
            "data": result
        }
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Error in create_subscription: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to process subscription",
                "error": str(e)
            }
        )

@router.post("/callback")
async def subscription_callback(
    callback_data: dict,
    db: Database = Depends(get_db)
):
    try:
        result = process_callback(callback_data, db)
        return result
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Error processing subscription callback: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to process subscription callback",
                "error": str(e)
            }
        )

@router.get(
    "/active",
    response_model=Union[SubscriptionResponse, TrialResponse]
)
async def get_active_subscription_endpoint(
    subscription: Union[SubscriptionResponse, TrialResponse] = Depends(get_active_subscription)
):
    return subscription

@router.get("/all", response_model=List[SubscriptionResponse])
async def get_all_subscriptions(
    user_and_token: tuple[TokenPayload, str] = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    try:
        current_user, _ = user_and_token
        subscriptions_cursor = db.subscriptions.find({"user_id": current_user.user_id}).sort("created_at", -1)
        subscriptions_list = [SubscriptionResponse.from_mongo(doc) for doc in subscriptions_cursor]
        return subscriptions_list
    except Exception as e:
        logger.error(f"Error retrieving subscriptions: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to retrieve subscriptions",
                "error": str(e)
            }
        )


@router.get("/admin/all", response_model=List[SubscriptionResponse])
async def get_all_subscriptions_admin(
    user_and_token: tuple[TokenPayload, str] = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    try:
        current_user, _ = user_and_token

        # ✅ Only allow if current_user.user_id matches your admin ID
        ADMIN_ID = "771126038328"
        if str(current_user.user_id) != ADMIN_ID:
            raise HTTPException(
                status_code=403,
                detail={
                    "status": "error",
                    "message": "You do not have permission to view all subscriptions"
                }
            )

        # ✅ Fetch all subscriptions (sorted newest first)
        subscriptions_cursor = db.subscriptions.find().sort("created_at", -1)
        subscriptions_list = [SubscriptionResponse.from_mongo(doc) for doc in subscriptions_cursor]

        return subscriptions_list
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Error retrieving all subscriptions for admin: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to retrieve all subscriptions",
                "error": str(e)
            }
        )

PLAN_DURATIONS = {
    "one_month": timedelta(days=30),
    "four_months": timedelta(days=30*4),
    "six_months": timedelta(days=30*6),
    "twelve_months": timedelta(days=365),
}

@router.put("/admin/update-status/{subscription_id}")
async def update_subscription_status(
    subscription_id: str,
    request: UpdateSubscriptionRequest,
    db: Database = Depends(get_db),
    user_and_token: tuple[TokenPayload, str] = Depends(get_current_user)
):
    current_user, _ = user_and_token

    # ✅ Only allow if current_user.user_id matches your admin ID
    ADMIN_ID = "771126038328"
    if str(current_user.user_id) != ADMIN_ID:
        raise HTTPException(
            status_code=403,
            detail={
                "status": "error",
                "message": "You do not have permission to update subscriptions"
            }
        )

    subscription = db.subscriptions.find_one({"_id": ObjectId(subscription_id)})
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")

    logger.info(f"Updating subscription {subscription_id} for user {subscription['user_id']} to status {request.status}")

    # Prepare update fields
    update_fields = {
        "status": request.status,
        "updated_at": datetime.utcnow()
    }

    # If marking as success, ensure all relevant fields are updated
    if request.status == "success":
        created_at = subscription.get("created_at")
        plan_id = subscription.get("plan_id")
        amount = subscription.get("amount")

        # Ensure created_at is datetime
        if isinstance(created_at, str):
            try:
                created_at = datetime.fromisoformat(created_at)
            except Exception as e:
                logger.error(f"Failed to parse created_at for subscription {subscription_id}: {str(e)}")
                created_at = None

        # Heal expires_at if missing and plan_id is valid
        if subscription.get("expires_at") is None and plan_id in PLAN_DURATIONS and created_at:
            expires_at = created_at + PLAN_DURATIONS[plan_id]
            update_fields["expires_at"] = expires_at
            logger.info(f"Healed expires_at for subscription {subscription_id} to {expires_at}")
        elif subscription.get("expires_at") is None:
            logger.warning(f"Could not heal expires_at for subscription {subscription_id}: missing created_at or invalid plan_id")

        # Update additional fields to ensure consistency
        update_fields.update({
            "confirmed_amount": amount if amount else subscription.get("confirmed_amount"),
            "result_code": subscription.get("result_code", 0),  # Default to 0 for success
            "result_desc": subscription.get("result_desc", "Manually updated to success"),
            "transaction_date": subscription.get("transaction_date", datetime.utcnow().isoformat()),
            "mpesa_receipt_number": subscription.get("mpesa_receipt_number", f"MANUAL-{subscription_id}")
        })

    # Update the subscription
    try:
        result = db.subscriptions.update_one(
            {"_id": ObjectId(subscription_id)},
            {"$set": update_fields}
        )
        if result.modified_count == 0:
            logger.warning(f"No changes applied to subscription {subscription_id}")
    except Exception as e:
        logger.error(f"Failed to update subscription {subscription_id}: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to update subscription",
                "error": str(e)
            }
        )

    # If marking success, cleanup old pending subscriptions
    if request.status == "success":
        user_id = subscription["user_id"]
        duplicates = db.subscriptions.find({
            "user_id": user_id,
            "status": "pending",
            "_id": {"$ne": ObjectId(subscription_id)}
        })
        duplicate_ids = [d["_id"] for d in duplicates]

        if duplicate_ids:
            try:
                db.subscriptions.delete_many({"_id": {"$in": duplicate_ids}})
                logger.info(f"Deleted {len(duplicate_ids)} duplicate pending subscriptions for user {user_id}")
            except Exception as e:
                logger.error(f"Failed to delete duplicate subscriptions for user {user_id}: {str(e)}")

    return {"status": "success", "message": "Subscription updated successfully"}