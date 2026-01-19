import logging
import os
import re
import tempfile
import pypandoc
import markdown
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional, List
from weasyprint import HTML
from app.models.lesson import LessonPlanRequest
from app.models.subscription import SubscriptionResponse
from app.services.mistral_service import clean_markdown, generate_lesson_plan
from app.dependencies.auth import get_api_key
from app.dependencies.jwt import get_current_user, TokenPayload
from app.dependencies.subscription import get_active_subscription
from app.config import settings, Settings
from app.db import get_db
from pymongo.database import Database
from datetime import datetime
from bson import ObjectId
import httpx


router = APIRouter(
    tags=["Lesson Plans"],
    prefix="/lesson-plan",
    responses={404: {"description": "Not found"}}
)

security = HTTPBearer()

def get_settings():
    return settings

class MarkdownInput(BaseModel):
    content: str


from fastapi.responses import StreamingResponse
from mistralai import Mistral, UserMessage
import json

@router.post("/v3/generate-and-save")
async def generate_and_save_lesson_plan_stream(
    request: LessonPlanRequest,
    user_and_token: tuple[TokenPayload, str] = Depends(get_current_user),
    api_key: str = Depends(get_api_key),
    settings: Settings = Depends(get_settings),
    db: Database = Depends(get_db)
):
    async def generate_stream():
        try:
            current_user, token = user_and_token
            client = Mistral(api_key=settings.new_mistral_api_key.get_secret_value())
            model = "mistral-large-latest"

            prompt = (
                f"You are an expert teacher/instructor in Kenyan Curriculums. "
                f"Create a comprehensive, high-quality lesson plan for a {request.duration}-minute class on '{request.topic}' "
                f"for {request.grade_level} students in {request.subject}.\n"
                f"Follow this structure:\n"
                "1. **Learning Objectives:** (3-5 clear bullet points)\n"
                "2. **Materials/Resources Needed:**\n"
                "3. **Lesson Introduction (Engage):**\n"
                "4. **Main Activities (Explore/Explain):**\n"
                "5. **Assessment (Evaluate):**\n"
                "6. **Differentiation/Adaptations:**\n"
                "7. **Closure/Reflection:**\n"
                "8. **Homework/Extension (if appropriate):**\n"
                "9. **Estimated Timing for Each Section:**\n"
                "10. **Opportunities for student collaboration, creativity, and critical thinking.**\n"
            )

            if request.user_query:
                prompt += f"\nAdditional instructions or context: {request.user_query}\n"

            prompt += (
                "\nReturn the lesson plan as plain text using Markdown syntax for formatting (e.g. # for headings, - for bullets). "
                "Do **not** use triple backticks (```) or any code fences. "
                "Just output raw markdown text directly, without wrapping it as a code block."
            )

            # Stream the response
            lesson_plan_content = ""
            async for chunk in client.chat.stream_async(
                model=model,
                messages=[UserMessage(content=prompt)],
                max_tokens=4000,
                temperature=0.3
            ):
                content = chunk.choices[0].delta.content or ""
                lesson_plan_content += content
                yield json.dumps({"type": "content", "data": content}) + "\n"

            # Clean the markdown content
            lesson_plan_content = clean_markdown(lesson_plan_content)

            # Save to DB
            lesson_plan_metadata = {
                "user_id": current_user.user_id,
                "subject": request.subject,
                "topic": request.topic,
                "grade_level": request.grade_level,
                "duration": request.duration,
                "content": lesson_plan_content,
                "created_at": datetime.now(datetime.timezone.utc()),
                "source": "user_generated"
            }
            result = db.lesson_plans.insert_one(lesson_plan_metadata)
            lesson_plan_id = str(result.inserted_id)

            # Simulate slot consumption (as in v2)
            slot_data = {
                "status": False,
                "message": "Slot consumption skipped",
                "remaining_slots": 0,
                "plans_generated": 0
            }

            # Send final metadata
            yield json.dumps({
                "type": "metadata",
                "data": {
                    "lesson_plan_id": lesson_plan_id,
                    "subject": request.subject,
                    "topic": request.topic,
                    "slot_info": slot_data
                }
            }) + "\n"

        except Exception as e:
            logging.exception("Error in streaming lesson plan generation")
            yield json.dumps({
                "type": "error",
                "data": {
                    "message": "Failed to generate or save lesson plan.",
                    "error": str(e)
                }
            }) + "\n"

    return StreamingResponse(
        generate_stream(),
        media_type="application/x-ndjson"
    )


@router.post("/generate-lesson-plan")
async def get_lesson_plan(
    request: LessonPlanRequest,
    api_key: str = Depends(get_api_key),
    settings: Settings = Depends(get_settings)
):
    try:
        result = generate_lesson_plan(
            api_key=settings.new_mistral_api_key.get_secret_value(),
            topic=request.topic,
            duration=request.duration,
            grade_level=request.grade_level,
            subject=request.subject,
            user_query=request.user_query or ""
        )

        return {
            "status": "success",
            "message": "Lesson plan generated successfully.",
            "data": {
                "lesson_plan": result,
                "subject": request.subject,
                "topic": request.topic
            }
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to generate lesson plan.",
                "error": str(e)
            }
        )

@router.post("/v2/generate-and-save")
async def generate_and_save_lesson_plan(
    request: LessonPlanRequest,
    user_and_token: tuple[TokenPayload, str] = Depends(get_current_user),
    api_key: str = Depends(get_api_key),
    settings: Settings = Depends(get_settings),
    db: Database = Depends(get_db)
):
    try:
        current_user, token = user_and_token  # ✅ Destructure both the TokenPayload and token

        # Generate lesson plan
        lesson_plan_content = generate_lesson_plan(
            api_key=settings.new_mistral_api_key.get_secret_value(),
            topic=request.topic,
            duration=request.duration,
            grade_level=request.grade_level,
            lesson_type=request.lesson_type,
            subject=request.subject,
            user_query=request.user_query or ""
        )

        # Save to DB
        lesson_plan_metadata = {
            "user_id": current_user.user_id,
            "subject": request.subject,
            "topic": request.topic,
            "grade_level": request.grade_level,
            "duration": request.duration,
            "content": lesson_plan_content,
            "created_at": datetime.utcnow(),
            "source": "user_generated"
        }
        result = db.lesson_plans.insert_one(lesson_plan_metadata)
        lesson_plan_id = str(result.inserted_id)

        # Consume a slot (❌ Commented out for now)
        slot_data = {
            "status": False,
            "message": "Slot consumption skipped",
            "remaining_slots": 0,
            "plans_generated": 0
        }

        """
        async with httpx.AsyncClient() as client:
            headers = {
                "Authorization": f"Bearer {token}",
                "accept": "application/json"
            }
            response = await client.post(
                "https://somobank.somocloud.org/api/user/plan/consume-slot/",
                headers=headers
            )
            if response.status_code == 200:
                slot_data = response.json()
                if not slot_data.get("status"):
                    logging.warning(f"Slot consumption returned unsuccessful: {slot_data.get('message')}")
            else:
                logging.error(f"Slot consumption failed: {response.status_code} - {response.text}")
                slot_data["message"] = f"Slot consumption failed: {response.text}"
        """

        return {
            "status": "success",
            "message": "Lesson plan generated and saved successfully.",
            "data": {
                "lesson_plan": lesson_plan_content,
                "subject": request.subject,
                "topic": request.topic,
                "lesson_plan_id": lesson_plan_id
            },
            "slot_info": slot_data
        }

    except Exception as e:
        logging.exception("Unhandled error in generate_and_save_lesson_plan")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to generate or save lesson plan.",
                "error": str(e)
            }
        )


# Response model for lesson plans
class LessonPlanResponse(BaseModel):
    lesson_plan_id: str
    subject: str
    topic: str
    grade_level: str
    duration: str
    content: str
    created_at: datetime
    source: str

    class Config:
        arbitrary_types_allowed = True
        json_encoders = {
            ObjectId: str,
            datetime: lambda v: v.isoformat()
        }

@router.get("/user-lesson-plans", response_model=List[LessonPlanResponse])
async def get_user_lesson_plans(
    user_and_token: tuple[TokenPayload, str] = Depends(get_current_user),
    db: Database = Depends(get_db),
    subject: Optional[str] = Query(None, description="Filter by subject"),
    topic: Optional[str] = Query(None, description="Filter by topic"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Number of items per page")
):
    """
    Retrieve lesson plans saved by the authenticated user, with optional filters and pagination.
    """
    try:
        current_user, _ = user_and_token
        query = {"user_id": current_user.user_id}

        # Add optional filters
        if subject:
            query["subject"] = {"$regex": subject, "$options": "i"}
        if topic:
            query["topic"] = {"$regex": topic, "$options": "i"}

        # Calculate pagination
        skip = (page - 1) * page_size
        cursor = db.lesson_plans.find(query).sort("created_at", -1).skip(skip).limit(page_size)
        lesson_plans = list(cursor)

        # Convert MongoDB documents to response model
        response = []
        for plan in lesson_plans:
            try:
                response.append(
                    LessonPlanResponse(
                        lesson_plan_id=str(plan["_id"]),
                        subject=plan.get("subject", ""),
                        topic=plan.get("topic", ""),
                        grade_level=plan.get("grade_level", ""),
                        duration=f"{plan['duration']} minutes" if isinstance(plan["duration"], int) else plan.get("duration", "0 minutes"),
                        content=plan.get("content", ""),
                        created_at=plan.get("created_at", datetime.utcnow()),
                        source=plan.get("source", "unknown")
                    )
                )
            except Exception as e:
                logging.error(f"Failed to process lesson plan {plan.get('_id')}: {str(e)}")
                continue  # Skip invalid documents

        if not response:
            logging.info(f"No lesson plans found for user {current_user.user_id}, page {page}")
            return []  # Return empty list instead of dictionary

        return response

    except Exception as e:
        logging.exception(f"Error retrieving lesson plans for user {current_user.user_id}, page {page}: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "status": "error",
                "message": "Failed to retrieve lesson plans.",
                "error": str(e)
            }
        )


@router.post("/convert/markdown-to-html", response_class=HTMLResponse)
async def markdown_to_html(data: MarkdownInput):
    html = markdown.markdown(data.content, extensions=["tables"])
    return f"<html><body>{html}</body></html>"

@router.post("/convert/markdown-to-pdf")
async def markdown_to_pdf(data: MarkdownInput, settings: Settings = Depends(get_settings)):
    if not data.content.strip():
        raise HTTPException(status_code=400, detail={
            "status": "error",
            "message": "Markdown content cannot be empty."
        })

    sanitized_content = sanitize_markdown_for_latex(data.content)
    logging.info("Sanitized Markdown content:\n%s", sanitized_content)

    with tempfile.NamedTemporaryFile(delete=False, suffix=".md") as tmp_md:
        tmp_md.write(sanitized_content.encode("utf-8"))
        md_path = tmp_md.name
    logging.info("Markdown written to temp file: %s", md_path)

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_pdf:
        pdf_path = tmp_pdf.name
    logging.info("Output PDF path prepared: %s", pdf_path)

    engine_used = None
    try:
        extra_args = [
            "-V", "geometry:margin=1.5cm",
            "--pdf-engine", "/usr/bin/xelatex",
            "-V", "mainfont=DejaVu Serif"
        ]
        logging.info("Running Pandoc with extra_args: %s", extra_args)

        pypandoc.convert_file(
            md_path,
            "pdf",
            format="md",
            outputfile=pdf_path,
            extra_args=extra_args
        )
        engine_used = "pandoc"
        logging.info("PDF successfully generated with Pandoc.")
    except RuntimeError as e:
        logging.warning("Pandoc conversion failed: %s", str(e))
        logging.info("Attempting WeasyPrint fallback...")

        try:
            html_content = markdown.markdown(sanitized_content, extensions=["fenced_code", "tables"])
            HTML(string=html_content).write_pdf(pdf_path)
            engine_used = "weasyprint"
            logging.info("PDF successfully generated using WeasyPrint fallback.")
        except Exception as weasy_error:
            logging.error("WeasyPrint also failed: %s", str(weasy_error))
            raise HTTPException(
                status_code=500,
                detail={
                    "status": "error",
                    "message": "Pandoc and WeasyPrint both failed.",
                    "error": f"{str(e)} | WeasyPrint: {str(weasy_error)}"
                }
            )

    response = FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename="converted.pdf"
    )

    def cleanup():
        for path in [md_path, pdf_path]:
            if path and os.path.exists(path):
                try:
                    os.unlink(path)
                    logging.info("Deleted temporary file: %s", path)
                except Exception as ex:
                    logging.warning("Failed to delete file %s: %s", path, ex)

    import atexit
    atexit.register(cleanup)

    logging.info("Returning PDF response (engine used: %s)", engine_used)
    return response

def sanitize_markdown_for_latex(markdown_text: str) -> str:
    # Replace Unicode fractions
    unicode_fractions = {
        "⅖": "2/5", "⅗": "3/5", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4"
    }
    for sym, val in unicode_fractions.items():
        markdown_text = markdown_text.replace(sym, val)

    # Remove LaTeX tags that could break rendering
    markdown_text = markdown_text.replace(r"\textbf{", "**").replace("}", "**")

    # Escape single-letter variables in parentheses like (P), (r)
    markdown_text = re.sub(r"\(\s*([A-Za-z0-9])\s*\)", r"\\(\1\\)", markdown_text)

    # Wrap equations in display mode if marked by '**Formula:**'
    markdown_text = re.sub(
        r"\*\*Formula:\*\*\s*\n(.+?)",
        lambda m: "**Formula:**\n\n\\[" + m.group(1).strip() + "\\]",
        markdown_text
    )

    # Escape standalone [text] that is not part of a markdown link
    try:
        markdown_text = re.sub(
            r"(?<!\\)\[(.+?)\](?!\()",  # not followed by '(' to avoid markdown links
            lambda m: f"\\[{m.group(1)}\\]",
            markdown_text
        )
    except re.error as regex_error:
        logging.error("Regex error in sanitize_markdown_for_latex: %s", regex_error)

    return markdown_text