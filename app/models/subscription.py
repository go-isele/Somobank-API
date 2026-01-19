from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, List, Literal
from bson import ObjectId

class SubscriptionRequest(BaseModel):
    phone: str
    plan_id: str
    amount: float

class SubscriptionResponse(BaseModel):
    id: str
    user_id: str
    plan_id: str
    phone: str
    amount: float
    status: str
    merchant_request_id: str
    checkout_request_id: str
    created_at: datetime
    expires_at: Optional[datetime] = None
    updated_at: datetime
    marketing_tag: Optional[str] = None
    benefits: Optional[List[str]] = None
    result_code: Optional[int] = None
    result_desc: Optional[str] = None
    mpesa_receipt_number: Optional[str] = None
    transaction_date: Optional[datetime] = None
    confirmed_amount: Optional[float] = None

    class Config:
        json_encoders = {ObjectId: str, datetime: lambda v: v.isoformat()}
        extra = 'allow'
        populate_by_name = True

    @classmethod
    def from_mongo(cls, data: dict):
        data['id'] = str(data.pop('_id'))
        if 'user_id' in data:
            data['user_id'] = str(data['user_id'])
        return cls(**data)

class SubscriptionPlanResponse(BaseModel):
    plan_id: str
    months: int
    price: float
    marketing_tag: Optional[str]
    benefits: List[str]



class UpdateSubscriptionRequest(BaseModel):
    status: Literal["pending", "success", "failed", "cancelled"] = Field(
        ...,
        description="New status of the subscription"
    )



class TrialResponse(BaseModel):
    user_id: str
    status: str
    plan: str
    remaining_requests: int
