from fastapi import FastAPI, HTTPException, APIRouter, Depends
from app.models.exams import GenerateExamRequest, GeneratedExamResponse
from app.services.exam_service import generate_exam_service
from app.config import settings, Settings


router = APIRouter(
    tags=["Generate Exams"],
    prefix="/generate_exam",
    responses={404: {"description": "Not found"}}
)

def get_settings():
    return settings

@router.post("", response_model=GeneratedExamResponse)
async def generate_exam(
    req: GenerateExamRequest,
    settings: Settings = Depends(get_settings)
):
    try:
        exam = await generate_exam_service(
            api_key=settings.new_mistral_api_key.get_secret_value(),
            req=req
        )
        print(f"Generated Exam: {exam}")
        return exam.dict()  # <--- Key change
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

