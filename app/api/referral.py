import uuid
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from pymongo.database import Database
from datetime import datetime
from app.dependencies.jwt import get_current_user, TokenPayload
from app.db import get_db

router = APIRouter(
    prefix="/referral",
    tags=["Referral"]
)

@router.post("/generate")
async def generate_referral_code(
    user: TokenPayload = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    user_id = user.user_id

    # Check if referral already exists
    existing = db.referrals.find_one({"user_id": user_id})
    if existing:
        return {
            "status": "exists",
            "referral_code": existing["referral_code"],
            "message": "Referral code already exists for this user."
        }

    # Generate a new unique referral code
    referral_code = str(uuid.uuid4()).replace("-", "")[:8].upper()

    db.referrals.insert_one({
        "user_id": user_id,
        "referral_code": referral_code,
        "created_at": datetime.utcnow()
    })

    return {
        "status": "created",
        "referral_code": referral_code,
        "message": "Referral code generated successfully."
    }


@router.get("/me")
async def get_my_referral_code(
    user: TokenPayload = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    referral = db.referrals.find_one({"user_id": user.user_id})
    if not referral:
        raise HTTPException(status_code=404, detail="Referral code not found")

    link = f"https://yourapp.com/register?ref={referral['referral_code']}"

    return {
        "referral_code": referral["referral_code"],
        "referral_link": link
    }


class SubmitReferralRequest(BaseModel):
    referral_code: str

@router.post("/submit")
async def submit_referral_code(
    request: SubmitReferralRequest,
    user: TokenPayload = Depends(get_current_user),
    db: Database = Depends(get_db)
):
    referral_code = request.referral_code.strip().upper()
    user_id = user.user_id

    # Check if user already submitted a referral
    existing = db.referrals.find_one({"user_id": user_id})
    if existing and existing.get("referred_by"):
        raise HTTPException(status_code=400, detail="Referral code already submitted")

    # Verify referral code exists and isn't user's own
    referrer = db.referrals.find_one({"referral_code": referral_code})
    if not referrer:
        raise HTTPException(status_code=404, detail="Referral code not found")

    if referrer["user_id"] == user_id:
        raise HTTPException(status_code=400, detail="Cannot refer yourself")

    # Upsert the referral record for this user
    db.referrals.update_one(
        {"user_id": user_id},
        {"$set": {
            "referred_by": referral_code,
            "updated_at": datetime.utcnow()
        }},
        upsert=True
    )

    return {
        "status": "success",
        "message": f"Referral code {referral_code} submitted successfully"
    }
