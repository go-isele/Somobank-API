# app/models/lesson.py

from pydantic import BaseModel, Field
from typing import Optional

class LessonPlanRequest(BaseModel):
    topic: str = Field(..., example="Photosynthesis")
    duration: int = Field(..., gt=0, example=45, description="Duration in minutes")
    grade_level: str = Field(..., example="Grade 6")
    subject: str = Field(..., example="Science")
    user_query: Optional[str] = Field(None, example="Focus on practical experiments and group activities")
