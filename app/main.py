import os
from fastapi import FastAPI
import pypandoc
from app.api.lesson_plan import router as lesson_router
from app.api.somoai import router as somo
from app.api.papers import router as papers
from app.api.generate_exam import router as generate_exam_router

app = FastAPI(
    title="SomoAI- Changing access to Education",
    description="An AI-powered platform for generating lesson plans and educational resources.",
    )

os.environ.setdefault('PYPANDOC_PANDOC', '/usr/bin/pandoc')

import logging
logging.getLogger('pypandoc').addHandler(logging.NullHandler())

print(pypandoc.get_pandoc_version())


app.include_router(lesson_router, prefix="/api", tags=["Lesson Plans"])
app.include_router(somo, prefix="/api", tags=["Question Generation"])
app.include_router(papers, prefix="/api", tags=["Past Papers"])
app.include_router(generate_exam_router, prefix="/api", tags=["Generate Exams"])
