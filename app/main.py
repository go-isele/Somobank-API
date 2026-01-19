import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from fastapi import FastAPI, Depends
import pypandoc
from app.api.onboarding import router as onboarding
from app.api.lesson_plan import router as lesson_router
from app.api.somoai import router as somo
from app.api.papers import router as papers
from app.api.exams import router as generate_exam_router
from app.api.upload_files import router as upload_files
from app.api.materials import router as materials_router
from app.api.payments import router as payments_router
from app.api.subscription import router as subscription_router
from app.dependencies.jwt import get_current_user

app = FastAPI(
    title="SomoAI- Changing access to Education",
    description="An AI-powered platform for generating lesson plans and educational resources.",
)

os.environ.setdefault('PYPANDOC_PANDOC', '/usr/bin/pandoc')

import logging
logging.getLogger('pypandoc').addHandler(logging.NullHandler())

# print(pypandoc.get_pandoc_version())

# Include routers with authentication for onboarding and generate_exam
app.include_router(
    onboarding,
    prefix="/api",
    tags=["Onboarding"]
)
app.include_router(
    generate_exam_router,
    prefix="/api",
    tags=["Generate Exams"],
    dependencies=[Depends(get_current_user)]  # Apply JWT authentication
)

app.include_router(
    upload_files,
    prefix="/api",
    tags=["File Uploads"],
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    materials_router,
    prefix="/api/materials",
    tags=["Materials"],
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    payments_router,
    prefix="/api/payments",
    tags=["Payments"]
)

app.include_router(
    subscription_router,
    prefix="/api",
    tags=["Subscription API"]
)


# Include unprotected routers
app.include_router(lesson_router, prefix="/api", tags=["Lesson Plans"])
app.include_router(somo, prefix="/api", tags=["Question Generation"])
app.include_router(papers, prefix="/api", tags=["Past Papers"])