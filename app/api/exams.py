import logging
import traceback
from typing import List
from fastapi import FastAPI, HTTPException, APIRouter, Depends
from app.models.exams import GenerateExamRequest, GeneratedExamResponse, Question
from app.models.subscription import SubscriptionResponse
from app.services.exam_service import generate_exam_service
from app.config import settings, Settings
from app.dependencies.subscription import get_active_subscription
from app.db import get_db
from bson import ObjectId

logger = logging.getLogger(__name__)

router = APIRouter(
    tags=["Generate Exams"],
    responses={404: {"description": "Not found"}}
)

def get_settings():
    return settings

@router.post("/generate_exam", response_model=GeneratedExamResponse)
async def generate_exam(
    req: GenerateExamRequest,
    settings: Settings = Depends(get_settings)
):
    try:
        exam = await generate_exam_service(
            api_key=settings.new_mistral_api_key.get_secret_value(),
            req=req
        )
        logger.info(f"Generated Exam: {exam}")
        return exam
    except Exception as e:
        # log full traceback
        logger.error(
            "Error generating exam:\n%s", traceback.format_exc()
        )
        raise HTTPException(status_code=500, detail="Internal Server Error")



@router.get("/exams", response_model=List[GeneratedExamResponse])
async def list_exams():
    try:
        db = get_db()
        exams_cursor = db.exams.find()
        exams = []

        for doc in exams_cursor:
            exams.append(
                GeneratedExamResponse(
                    id=int(doc["_id"].generation_time.timestamp()),  # keep int id for Android
                    title=doc["title"],
                    subject=doc["subject"],
                    examType=doc["examType"],
                    questions=[Question(**q) for q in doc["questions"]],
                )
            )
        return exams

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))