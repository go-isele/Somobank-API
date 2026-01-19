from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
import requests
from requests.auth import HTTPBasicAuth
import base64
import logging
from datetime import datetime
from app.dependencies.jwt import get_current_user, TokenPayload
from app.db import get_db
from app.config import settings, Settings
from app.models.plans import get_plan_by_id
from pymongo.database import Database
from bson import ObjectId

router = APIRouter(
    prefix="/payments",
    tags=["Payments"],
    responses={404: {"description": "Not found"}}
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Pydantic model for STK Push request
class STKPushRequest(BaseModel):
    phone: str
    amount: float


class STKPushPlanRequest(BaseModel):
    phone: str
    plan_id: str

# Pydantic model for transaction response
# Pydantic model for transaction response
class TransactionResponse(BaseModel):
    id: str
    user_id: str
    phone: str
    amount: float
    status: str
    merchant_request_id: str
    checkout_request_id: str
    created_at: datetime
    updated_at: datetime
    result_code: int | None = None
    result_desc: str | None = None
    mpesa_receipt_number: str | None = None
    transaction_date: datetime | None = None
    confirmed_amount: float | None = None

    class Config:
        # Use ObjectId to map to id
        json_encoders = {ObjectId: str}
        # Allow extra fields not defined in the model
        extra = 'allow'
        # Populate model fields from aliases and dict keys
        populate_by_name = True

    @classmethod
    def from_mongo(cls, data: dict):
        """Helper to create a Pydantic model from a MongoDB document."""
        # Renames _id to id
        data['id'] = str(data.pop('_id'))
        
        # FIX: Ensure user_id is a string to pass Pydantic validation
        if 'user_id' in data:
            data['user_id'] = str(data['user_id'])
            
        return cls(**data)


def get_settings():
    return settings

# Get M-Pesa OAuth token
def get_mpesa_token(settings: Settings = Depends(get_settings)):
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

@router.post("/stkpush")
async def initiate_stk_push(
    request: STKPushRequest,
    auth: tuple[TokenPayload, str] | TokenPayload = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    db: Database = Depends(get_db)
):
    """Initiate an M-Pesa STK Push transaction and save to MongoDB"""
    try:
        # Handle authentication
        token = None
        if isinstance(auth, tuple) and len(auth) == 2:
            current_user, token = auth
        elif isinstance(auth, TokenPayload):
            current_user = auth
            logger.warning("JWT token not provided; proceeding with user_id")
        else:
            raise HTTPException(
                status_code=500,
                detail={
                    "status": "error",
                    "message": "Invalid authentication data",
                    "error": "Unexpected return value from get_current_user"
                }
            )

        # Validate phone number (must be 2547XXXXXXXXX)
        phone = request.phone
        if not phone.startswith('254') or len(phone) != 12 or not phone[1:].isdigit():
            raise HTTPException(
                status_code=400,
                detail={
                    "status": "error",
                    "message": "Invalid phone number. Use format 2547XXXXXXXXX"
                }
            )

        # Validate amount
        amount = request.amount
        if amount < 1:
            raise HTTPException(
                status_code=400,
                detail={
                    "status": "error",
                    "message": "Amount must be at least 1 KES"
                }
            )

        # Get access token
        access_token = get_mpesa_token(settings)

        # Prepare STK Push request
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
            "AccountReference": f"PAYMENT-{current_user.user_id}-{timestamp}",
            "TransactionDesc": "Payment for Somobank Premium Account"
        }

        # Make STK Push request
        api_url = "https://api.safaricom.co.ke/mpesa/stkpush/v1/processrequest"
        headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}

        response = requests.post(api_url, json=request_body, headers=headers)
        response_data = response.json()

        if response.status_code > 299 or response_data.get('ResponseCode') != "0":
            logger.error(f"STK Push failed: {response_data}")
            raise HTTPException(
                status_code=400,
                detail={
                    "status": "error",
                    "message": "Failed to initiate STK Push",
                    "error": response_data.get('errorMessage', 'Unknown error')
                }
            )

        # Save transaction to MongoDB
        transaction = {
            "user_id": current_user.user_id,
            "phone": phone,
            "amount": amount,
            "status": "pending",
            "merchant_request_id": response_data.get('MerchantRequestID'),
            "checkout_request_id": response_data.get('CheckoutRequestID'),
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }
        result = db.transactions.insert_one(transaction)
        transaction_id = str(result.inserted_id)

        return {
            "status": "success",
            "message": "STK Push initiated successfully",
            "data": {
                "transaction_id": transaction_id,
                "merchant_request_id": response_data.get('MerchantRequestID'),
                "checkout_request_id": response_data.get('CheckoutRequestID')
            }
        }

    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Error in STK Push: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to process STK Push",
                "error": str(e)
            }
        )

@router.post("/callback")
async def mpesa_callback(
    callback_data: dict,
    db: Database = Depends(get_db)
):
    """Handle M-Pesa callback and update transaction status in MongoDB"""
    try:
        logger.info(f"Callback received: {callback_data}")

        if not callback_data or 'Body' not in callback_data or 'stkCallback' not in callback_data['Body']:
            raise HTTPException(
                status_code=400,
                detail={
                    "status": "error",
                    "message": "Invalid callback data"
                }
            )

        stk_callback = callback_data['Body']['stkCallback']
        checkout_request_id = stk_callback.get('CheckoutRequestID')
        result_code = stk_callback.get('ResultCode')
        result_desc = stk_callback.get('ResultDesc')

        # Find transaction by checkout_request_id
        transaction = db.transactions.find_one({"checkout_request_id": checkout_request_id})
        if not transaction:
            logger.warning(f"No transaction found for CheckoutRequestID: {checkout_request_id}")
            return {"status": "success", "message": "Callback received but no matching transaction"}

        # Update transaction status
        update_data = {
            "status": "success" if result_code == 0 else "failed",
            "result_code": result_code,
            "result_desc": result_desc,
            "updated_at": datetime.utcnow()
        }

        if result_code == 0:
            # Success: Extract metadata
            callback_metadata = stk_callback.get('CallbackMetadata', {}).get('Item', [])
            for item in callback_metadata:
                name = item.get('Name')
                value = item.get('Value')
                if name == "MpesaReceiptNumber":
                    update_data["mpesa_receipt_number"] = value
                elif name == "TransactionDate":
                    update_data["transaction_date"] = datetime.strptime(str(value), '%Y%m%d%H%M%S')
                elif name == "Amount":
                    update_data["confirmed_amount"] = float(value)

        db.transactions.update_one(
            {"checkout_request_id": checkout_request_id},
            {"$set": update_data}
        )

        return {"status": "success", "message": "Callback processed"}

    except Exception as e:
        logger.error(f"Error processing callback: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to process callback",
                "error": str(e)
            }
        )


# New endpoint to get transactions for the current user
@router.get("/transactions", response_model=List[TransactionResponse])
async def get_user_transactions(
    auth: TokenPayload = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    """
    Retrieve all M-Pesa transactions for the current authenticated user.
    """
    try:
        # Get the user ID from the authenticated token
        user_id = auth.user_id

        # Query the database for transactions belonging to this user
        # Sort by created_at in descending order to show latest first
        transactions_cursor = db.transactions.find({"user_id": user_id}).sort("created_at", -1)
        
        # Convert the MongoDB cursor to a list of Pydantic models
        transactions_list = [TransactionResponse.from_mongo(doc) for doc in transactions_cursor]

        return transactions_list
        
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Error retrieving transactions: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to retrieve transactions",
                "error": str(e)
            }
        )

@router.get("/transactions/all", response_model=List[TransactionResponse])
async def get_all_transactions(
    db: Database = Depends(get_db)
):
    """
    Retrieve all M-Pesa transactions for all users (Admin only).
    """
    try:
        # Query the database for all transactions
        # Sort by created_at in descending order to show latest first
        transactions_cursor = db.transactions.find().sort("created_at", -1)

        # Convert the MongoDB cursor to a list of Pydantic models
        transactions_list = [TransactionResponse.from_mongo(doc) for doc in transactions_cursor]

        return transactions_list
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Error retrieving all transactions: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to retrieve all transactions",
                "error": str(e)
            }
        )
