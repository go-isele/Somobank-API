import logging
import requests
from requests.auth import HTTPBasicAuth
import base64
from datetime import datetime, timedelta
from fastapi import HTTPException
from app.config import Settings, settings
from pymongo.database import Database
from app.models.subscription import SubscriptionPlanResponse
from typing import List
from fastapi import Depends, HTTPException
from pymongo.database import Database
from datetime import datetime
from app.dependencies.jwt import get_current_user, TokenPayload
from app.db import get_db

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Subscription plans aligned with client app
SUBSCRIPTION_PLANS = {
    "four_months": {
        "months": 4,
        "amount": 300.0,  # KES
        "duration_days": 120,  # Approx 4 months
        "marketing_tag": None,
        "benefits": [
            "Full Access to Premium Features",
            "Unlimited Lesson Plan Generations",
            "Unlimited Exam & Quiz Creation",
            "Priority Support"
        ]
    },
    "six_months": {
        "months": 6,
        "amount": 500.0,  # KES
        "duration_days": 180,  # Approx 6 months
        "marketing_tag": "Most Popular",
        "benefits": [
            "Unlimited Lesson Plan Generations",
            "Effortlessly Create Exams & Quizzes",
            "Secure Cloud Storage for all your files",
            "Dedicated Priority Support",
            "Save 33% Today!"
        ]
    },
    "twelve_months": {
        "months": 12,
        "amount": 700.0,  # KES
        "duration_days": 365,  # Approx 12 months
        "marketing_tag": "Best Value",
        "benefits": [
            "Unlimited Lesson Plan Generations",
            "Effortlessly Create Exams & Quizzes",
            "Secure Cloud Storage for all your files",
            "Dedicated Priority Support",
            "Unlock All New Features First",
            "Save a massive 42%!"
        ]
    }
}


async def decrement_free_credits(
    user_and_token: tuple[TokenPayload, str] = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    current_user, _ = user_and_token

    trial = db.subscriptions.find_one({
        "user_id": current_user.user_id,
        "type": "free_trial"
    })

    if not trial:
        raise HTTPException(
            status_code=403,
            detail={
                "status": "error",
                "message": "No free trial available. Please subscribe to continue."
            }
        )

    if trial.get("credits", 0) <= 0:
        raise HTTPException(
            status_code=403,
            detail={
                "status": "error",
                "message": "Your free credits are exhausted. Please subscribe to continue."
            }
        )

    # Decrement one credit
    db.subscriptions.update_one(
        {"_id": trial["_id"]},
        {"$inc": {"credits": -1}, "$set": {"updated_at": datetime.utcnow()}}
    )


def get_mpesa_token(settings: Settings) -> str:
    consumer_key = settings.safaricom_consumer_key.get_secret_value()
    consumer_secret = settings.safaricom_consumer_secret.get_secret_value()
    api_url = "https://api.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials"

    try:
        r = requests.get(api_url, auth=HTTPBasicAuth(consumer_key, consumer_secret))
        r.raise_for_status()
        return r.json()['access_token']
    except requests.RequestException as e:
        logger.error(f"Failed to get M-Pesa token: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to authenticate your request",
                "error": str(e)
            }
        )

def initiate_stk_push(
    phone: str,
    amount: float,
    plan_id: str,
    user_id: str,
    settings: Settings,
    db: Database
) -> dict:
    if plan_id not in SUBSCRIPTION_PLANS:
        raise HTTPException(
            status_code=400,
            detail={"status": "error", "message": f"Invalid plan_id. Available plans: {list(SUBSCRIPTION_PLANS.keys())}"}
        )

    if not phone.startswith('254') or len(phone) != 12 or not phone[1:].isdigit():
        raise HTTPException(
            status_code=400,
            detail={"status": "error", "message": "Invalid phone number. Use format 2547XXXXXXXXX"}
        )

    expected_amount = SUBSCRIPTION_PLANS[plan_id]["amount"]
    if amount != expected_amount:
        raise HTTPException(
            status_code=400,
            detail={"status": "error", "message": f"Invalid amount. Expected {expected_amount} KES for {plan_id}"}
        )

    # ✅ Block duplicate pending subscription for this plan
    existing_pending = db.subscriptions.find_one({
        "user_id": user_id,
        "plan_id": plan_id,
        "status": "pending"
    })
    if existing_pending:
        raise HTTPException(
            status_code=400,
            detail={"status": "error", "message": "You already have a pending subscription for this plan"}
        )

    # ✅ Block active subscriptions
    existing_subscription = db.subscriptions.find_one({
        "user_id": user_id,
        "status": "success",
        "expires_at": {"$gt": datetime.utcnow()}
    })
    if existing_subscription:
        raise HTTPException(
            status_code=400,
            detail={"status": "error", "message": "You already have an active subscription."}
        )

    # Initiate M-Pesa STK Push
    access_token = get_mpesa_token(settings)
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    encode_data = f"{settings.safaricom_shortcode}{settings.safaricom_passkey.get_secret_value()}{timestamp}".encode()
    password = base64.b64encode(encode_data).decode('utf-8')

    request_body = {
        "BusinessShortCode": settings.safaricom_shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": "CustomerBuyGoodsOnline",
        "Amount": str(int(amount)),
        "PartyA": phone,
        "PartyB": 5676840,
        "PhoneNumber": phone,
        "CallBackURL": settings.safaricom_callback_url,
        "AccountReference": f"SUBSCRIPTION-{user_id}-{timestamp}",
        "TransactionDesc": f"Subscription for {plan_id}"
    }

    api_url = "https://api.safaricom.co.ke/mpesa/stkpush/v1/processrequest"
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}

    response = requests.post(api_url, json=request_body, headers=headers)
    response_data = response.json()

    if response.status_code > 299 or response_data.get('ResponseCode') != "0":
        logger.error(f"STK Push failed: {response_data}")
        raise HTTPException(
            status_code=400,
            detail={"status": "error", "message": "Failed to initiate STK Push", "error": response_data.get('errorMessage', 'Unknown error')}
        )

    # Store minimal subscription data as "pending"
    subscription = {
        "user_id": user_id,
        "plan_id": plan_id,
        "phone": phone,
        "amount": amount,
        "status": "pending",
        "merchant_request_id": response_data.get('MerchantRequestID'),
        "checkout_request_id": response_data.get('CheckoutRequestID'),
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "expires_at": None,  # set later on success
    }
    result = db.subscriptions.insert_one(subscription)
    subscription_id = str(result.inserted_id)

    return {
        "subscription_id": subscription_id,
        "merchant_request_id": response_data.get('MerchantRequestID'),
        "checkout_request_id": response_data.get('CheckoutRequestID')
    }

def process_callback(callback_data: dict, db: Database) -> dict:
    logger.info(f"Subscription callback received: {callback_data}")

    if not callback_data or 'Body' not in callback_data or 'stkCallback' not in callback_data['Body']:
        raise HTTPException(
            status_code=400,
            detail={"status": "error", "message": "Invalid callback data"}
        )

    stk_callback = callback_data['Body']['stkCallback']
    checkout_request_id = stk_callback.get('CheckoutRequestID')
    result_code = stk_callback.get('ResultCode')
    result_desc = stk_callback.get('ResultDesc')

    subscription = db.subscriptions.find_one({"checkout_request_id": checkout_request_id})
    if not subscription:
        logger.warning(f"No subscription found for CheckoutRequestID: {checkout_request_id}")
        return {"status": "success", "message": "Callback received but no matching subscription"}

    update_data = {
        "status": "success" if result_code == 0 else "failed",
        "result_code": result_code,
        "result_desc": result_desc,
        "updated_at": datetime.utcnow()
    }

    if result_code == 0:
        callback_metadata = stk_callback.get('CallbackMetadata', {}).get('Item', [])
        receipt = None
        txn_date = None
        confirmed_amount = None

        for item in callback_metadata:
            name = item.get('Name')
            value = item.get('Value')
            if name == "MpesaReceiptNumber":
                receipt = value
            elif name == "TransactionDate":
                txn_date = datetime.strptime(str(value), '%Y%m%d%H%M%S')
            elif name == "Amount":
                confirmed_amount = float(value)

        # ✅ finalize subscription only now
        plan_id = subscription["plan_id"]
        update_data.update({
            "mpesa_receipt_number": receipt,
            "transaction_date": txn_date,
            "confirmed_amount": confirmed_amount,
            "expires_at": datetime.utcnow() + timedelta(days=SUBSCRIPTION_PLANS[plan_id]["duration_days"]),
            "marketing_tag": SUBSCRIPTION_PLANS[plan_id]["marketing_tag"],
            "benefits": SUBSCRIPTION_PLANS[plan_id]["benefits"]
        })

    db.subscriptions.update_one(
        {"checkout_request_id": checkout_request_id},
        {"$set": update_data}
    )

    return {"status": "success", "message": "Subscription callback processed"}

def get_available_plans() -> List[SubscriptionPlanResponse]:
    return [
        SubscriptionPlanResponse(
            plan_id=plan_id,
            months=details["months"],
            price=details["amount"],
            marketing_tag=details["marketing_tag"],
            benefits=details["benefits"]
        )
        for plan_id, details in SUBSCRIPTION_PLANS.items()
    ]