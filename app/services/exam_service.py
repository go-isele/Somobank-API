import json
from app.models.exams import GeneratedExamResponse, Question
from app.services.mistral_service import generate_exam_with_mistral


async def generate_exam_service(api_key, req, exam_id_counter: int = 1):
    subject_name = req.subjectId
    exam_title = f"{subject_name} {req.examType}"

    # Call Mistral LLM (returns Python list from extractor)
    questions = await generate_exam_with_mistral(
        api_key, req.examType, subject_name, req.topics, req.numQuestions
    )

    print(f"LLM Output Parsed: {questions}")

    # Build response
    exam = GeneratedExamResponse(
        id=exam_id_counter,
        title=exam_title,
        subject=subject_name,
        examType=req.examType,
        questions=[Question(**q) for q in questions]
    )

    return exam


