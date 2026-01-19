from app.db import get_db
from app.models.exams import GeneratedExamResponse, GenerateExamRequest
from app.services.mistral_service import generate_exam_with_mistral
from bson import ObjectId

async def generate_exam_service(api_key, req: GenerateExamRequest):
    db = get_db()
    exams_collection = db["exams"]

    # Generate exam from LLM
    exam = await generate_exam_with_mistral(
        api_key=api_key,
        exam_type=req.examType,
        subject=req.subjectId,
        topics=req.topics,
        num_questions=req.numQuestions,
    )

    # Add title and grade level
    exam.title = f"{req.subjectId} {req.gradeLevel} {req.examType}"

    # Generate integer examId
    exam_id = get_next_exam_id(db)
    exam.id = exam_id

    # Prepare dict for Mongo (store both integer id + default _id)
    exam_dict = exam.dict()
    result = exams_collection.insert_one(exam_dict)

    return exam


def get_next_exam_id(db):
    counters = db["counters"]
    ret = counters.find_one_and_update(
        {"_id": "examid"},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=True
    )
    return ret["seq"]
