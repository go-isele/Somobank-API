from fastapi import APIRouter, HTTPException, Query
from pathlib import Path
import logging
import mimetypes
from fastapi.responses import FileResponse, JSONResponse
from enum import Enum

router = APIRouter()
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# Define allowed curricula
class Curriculum(str, Enum):
    KCSE = "kcse"
    CBC = "cbc"
    IGCSE = "igcse"
    OTHER = "other"

def normalize_subject_name(subject: str) -> str:
    """Normalize subject name for consistent storage."""
    return subject.strip().lower().replace(" ", "_")

@router.get("/pastpapers/{subject}")
async def list_past_papers(
    subject: str,
    curriculum: Curriculum = Query(Curriculum.KCSE, description="Curriculum type")
):
    try:
        normalized_subject = normalize_subject_name(subject)
        subject_path = DATA_DIR / curriculum.value / normalized_subject

        if not subject_path.exists() or not subject_path.is_dir():
            raise HTTPException(status_code=404, detail=f"Subject '{normalized_subject}' not found in curriculum '{curriculum.value}'")

        files = [
            str(p.relative_to(subject_path)) for p in subject_path.rglob("*")
            if p.is_file()
        ]
        return {
            "curriculum": curriculum.value,
            "subject": normalized_subject,
            "files": sorted(files)
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing past papers: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={"error": "Failed to list past papers", "detail": str(e)}
        )

@router.get("/download")
async def download_file(
    subject: str = Query(...),
    filepath: str = Query(...),
    curriculum: Curriculum = Query(Curriculum.KCSE, description="Curriculum type")
):
    try:
        normalized_subject = normalize_subject_name(subject)
        subject_path = DATA_DIR / curriculum.value / normalized_subject
        target_file = subject_path / Path(filepath)

        logger.info(f"Curriculum: {curriculum.value}")
        logger.info(f"Subject: {normalized_subject}")
        logger.info(f"Raw filepath: {filepath}")
        logger.info(f"Resolved target: {target_file}")

        resolved_file = target_file.resolve(strict=True)
        resolved_subject_path = subject_path.resolve(strict=True)
        resolved_file.relative_to(resolved_subject_path)  # Prevent path traversal

        if not resolved_file.is_file():
            raise HTTPException(status_code=404, detail="File not found")

        mime_type, _ = mimetypes.guess_type(str(resolved_file))
        media_type = mime_type or "application/octet-stream"

        return FileResponse(
            path=str(resolved_file),
            filename=resolved_file.name,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{resolved_file.name}"'}
        )
    except FileNotFoundError:
        logger.error("File not found")
        raise HTTPException(status_code=404, detail="File not found")
    except ValueError:
        logger.error("Attempted path traversal")
        raise HTTPException(status_code=400, detail="Invalid file path")
    except Exception as e:
        logger.exception("Unexpected error during file download")
        return JSONResponse(status_code=500, content={"error": str(e)})