from pydantic import BaseModel
from typing import List

class CurriculumSchema(BaseModel):
    id: int
    name: str

class ClassLevelSchema(BaseModel):
    id: int
    name: str
    curriculumId: int

class ClassSubjectSchema(BaseModel):
    id: int
    subjectId: int
    subjectName: str
    classLevelId: int

class OnboardingSeedResponse(BaseModel):
    curricula: List[CurriculumSchema]
    class_levels: List[ClassLevelSchema]
    class_subjects: List[ClassSubjectSchema]
