from pydantic import BaseModel
from typing import List


class GenerateExamRequest(BaseModel):
    examType: str
    subjectId: str
    gradeLevel: str
    topics: List[str]
    numQuestions: int

class Question(BaseModel):
    question: str
    solution: str
    answer: str

class GeneratedExamResponse(BaseModel):
    id: int
    title: str
    subject: str
    examType: str
    questions: List[Question]
