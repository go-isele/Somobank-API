from fastapi import APIRouter, HTTPException, Query
from pathlib import Path
import logging
import mimetypes


from fastapi.responses import FileResponse, JSONResponse

router = APIRouter()
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


def normalize_subject_name(subject: str) -> str:
    return subject.strip().lower().replace(" ", "_")


@router.get("/pastpapers/{subject}")
def list_past_papers(subject: str):
    normalized_subject = normalize_subject_name(subject)
    subject_path = DATA_DIR / normalized_subject

    if not subject_path.exists() or not subject_path.is_dir():
        raise HTTPException(status_code=404, detail="Subject not found")

    files = [
        str(p.relative_to(subject_path)) for p in subject_path.rglob("*")
        if p.is_file()
    ]
    return {"subject": normalized_subject, "files": sorted(files)}



@router.get("/download")
async def download_file(subject: str = Query(...), filepath: str = Query(...)):
    try:
        normalized_subject = normalize_subject_name(subject)
        subject_path = DATA_DIR / normalized_subject
        target_file = subject_path / Path(filepath)

        logger.info(f"Subject: {normalized_subject}")
        logger.info(f"Raw filepath: {filepath}")
        logger.info(f"Resolved target: {target_file}")

        resolved_file = target_file.resolve(strict=True)
        resolved_subject_path = subject_path.resolve(strict=True)
        resolved_file.relative_to(resolved_subject_path)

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

