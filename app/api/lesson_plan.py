import logging
import os
import re
import tempfile
import pypandoc
import markdown
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel
from weasyprint import HTML
from app.models.lesson import LessonPlanRequest
from app.services.mistral_service import generate_lesson_plan
from app.dependencies.auth import get_api_key
from app.config import settings, Settings

router = APIRouter(
    tags=["Lesson Plans"],
    prefix="/lesson-plan",
    responses={404: {"description": "Not found"}}
)

def get_settings():
    return settings

class MarkdownInput(BaseModel):
    content: str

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

    # Schedule cleanup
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

