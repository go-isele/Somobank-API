from pydantic import BaseModel
from typing import List, Optional

class SubscriptionPlan(BaseModel):
    id: str
    months: int
    price: float
    marketingTag: Optional[str]
    benefits: List[str]

# Static definition of plans (same as in client)
PLAN_OPTIONS = [
    SubscriptionPlan(
        id="plan_4m",
        months=4,
        price=300,
        marketingTag=None,
        benefits=[
            "Full Access to Premium Features",
            "Unlimited Lesson Plan Generations",
            "Unlimited Exam & Quiz Creation",
            "Priority Support"
        ]
    ),
    SubscriptionPlan(
        id="plan_6m",
        months=6,
        price=500,
        marketingTag="Most Popular",
        benefits=[
            "Unlimited Lesson Plan Generations",
            "Effortlessly Create Exams & Quizzes",
            "Secure Cloud Storage for all your files",
            "Dedicated Priority Support",
            "Save 33% Today!"
        ]
    ),
    SubscriptionPlan(
        id="plan_12m",
        months=12,
        price=700,
        marketingTag="Best Value",
        benefits=[
            "Unlimited Lesson Plan Generations",
            "Effortlessly Create Exams & Quizzes",
            "Secure Cloud Storage for all your files",
            "Dedicated Priority Support",
            "Unlock All New Features First",
            "Save a massive 42%!"
        ]
    ),
]

def get_plan_by_id(plan_id: str) -> SubscriptionPlan | None:
    return next((p for p in PLAN_OPTIONS if p.id == plan_id), None)
