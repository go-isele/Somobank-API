from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status, Query
from fastapi.responses import StreamingResponse
from app.dependencies.jwt import get_current_user, TokenPayload
from app.db import get_gridfs, get_db
from gridfs import GridFS
from pymongo.database import Database
from enum import Enum
from datetime import datetime
from bson import ObjectId
import io
from typing import Tuple  # Added for type hinting

router = APIRouter()

# Define allowed file types and categories
class FileType(str, Enum):
    CAT = "cat"
    MOCK = "mock"
    KCSE = "kcse"
    WORKSHEET = "worksheet"
    NOTES = "notes"
    QUESTION_BANK = "question_bank"

class Curriculum(str, Enum):
    KCSE = "kcse"
    CBC = "cbc"
    IGCSE = "igcse"
    OTHER = "other"

class ClassLevel(str, Enum):
    GRADE_1 = "grade_1"
    GRADE_2 = "grade_2"
    GRADE_3 = "grade_3"
    GRADE_4 = "grade_4"
    GRADE_5 = "grade_5"
    GRADE_6 = "grade_6"
    GRADE_7 = "grade_7"
    GRADE_8 = "grade_8"
    FORM_1 = "form_1"
    FORM_2 = "form_2"
    FORM_3 = "form_3"
    FORM_4 = "form_4"
    OTHER = "other"

# Allowed file extensions
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".png", ".jpg", ".jpeg"}

def validate_file_extension(filename: str) -> bool:
    """Validate if the file extension is allowed."""
    return any(filename.lower().endswith(ext) for ext in ALLOWED_EXTENSIONS)

def normalize_subject_name(subject: str) -> str:
    """Normalize subject name for consistent storage."""
    return subject.strip().lower().replace(" ", "_")

@router.post("/upload-file")
async def upload_file(
    file: UploadFile = File(...),
    file_type: FileType = FileType.CAT,
    curriculum: Curriculum = Curriculum.KCSE,
    class_level: ClassLevel = ClassLevel.OTHER,
    subject: str | None = None,
    file_name: str | None = None,
    current_user: Tuple[TokenPayload, str] = Depends(get_current_user),  # Updated to tuple
    gridfs: GridFS = Depends(get_gridfs),
    db: Database = Depends(get_db)
):
    try:
        token_payload, _ = current_user  # Extract TokenPayload from tuple, ignore token string
        # Validate file extension
        if not validate_file_extension(file.filename):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "Invalid file type",
                    "allowed_extensions": list(ALLOWED_EXTENSIONS),
                    "filename": file.filename
                }
            )

        # Use provided file_name or default to filename
        display_name = file_name or file.filename
        if not validate_file_extension(display_name):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "Invalid fileName extension",
                    "allowed_extensions": list(ALLOWED_EXTENSIONS),
                    "fileName": display_name
                }
            )

        # Normalize subject if provided
        normalized_subject = normalize_subject_name(subject) if subject else None

        # Store file in GridFS
        file_id = gridfs.put(
            file.file,
            filename=file.filename,
            metadata={
                "user_id": token_payload.user_id,  # Use token_payload.user_id
                "file_type": file_type.value,
                "curriculum": curriculum.value,
                "class_level": class_level.value,
                "subject": normalized_subject,
                "uploaded_at": datetime.utcnow(),
                "fileName": display_name,
                "source": "user_uploaded"
            }
        )

        # Store metadata in files_metadata
        metadata = {
            "file_id": file_id,
            "filename": file.filename,
            "fileName": display_name,
            "file_type": file_type.value,
            "curriculum": curriculum.value,
            "class_level": class_level.value,
            "subject": normalized_subject,
            "user_id": token_payload.user_id,  # Use token_payload.user_id
            "uploaded_at": datetime.utcnow(),
            "content_type": file.content_type,
            "source": "user_uploaded"
        }
        db.files_metadata.insert_one(metadata)

        return {
            "message": "File uploaded successfully",
            "file_id": str(file_id),
            "filename": file.filename,
            "fileName": display_name,
            "file_type": file_type.value,
            "curriculum": curriculum.value,
            "class_level": class_level.value,
            "subject": normalized_subject,
            "user_id": token_payload.user_id,  # Use token_payload.user_id
            "uploaded_at": metadata["uploaded_at"].isoformat()
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "Failed to upload file", "detail": str(e)}
        )

@router.get("/user-files")
async def get_user_files(
    current_user: Tuple[TokenPayload, str] = Depends(get_current_user),  # Updated to tuple
    db: Database = Depends(get_db),
    curriculum: Curriculum | None = Query(None, description="Filter by curriculum"),
    class_level: ClassLevel | None = Query(None, description="Filter by class level"),
    subject: str | None = Query(None, description="Filter by subject")
):
    try:
        token_payload, _ = current_user  # Extract TokenPayload from tuple, ignore token string
        query = {"user_id": token_payload.user_id, "source": "user_uploaded"}  # Use token_payload.user_id
        if curriculum:
            query["curriculum"] = curriculum.value
        if class_level:
            query["class_level"] = class_level.value
        if subject:
            query["subject"] = normalize_subject_name(subject)

        files = db.files_metadata.find(query)
        file_list = [
            {
                "file_id": str(file["file_id"]),
                "filename": file["filename"],
                "fileName": file["fileName"],
                "file_type": file["file_type"],
                "curriculum": file.get("curriculum", ""),
                "class_level": file.get("class_level", ""),
                "subject": file.get("subject", ""),
                "uploaded_at": file["uploaded_at"].isoformat(),
                "content_type": file["content_type"]
            }
            for file in files
        ]
        return {
            "message": "Files retrieved successfully",
            "user_id": token_payload.user_id,  # Use token_payload.user_id
            "files": file_list,
            "count": len(file_list)
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "Failed to retrieve files", "detail": str(e)}
        )

@router.get("/file/{file_id}")
async def get_file(
    file_id: str,
    current_user: Tuple[TokenPayload, str] = Depends(get_current_user),  # Updated to tuple
    gridfs: GridFS = Depends(get_gridfs),
    db: Database = Depends(get_db)
):
    try:
        token_payload, _ = current_user  # Extract TokenPayload from tuple, ignore token string
        try:
            oid = ObjectId(file_id)
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error": "Invalid file ID"}
            )

        metadata = db.files_metadata.find_one({"file_id": oid, "user_id": token_payload.user_id, "source": "user_uploaded"})  # Use token_payload.user_id
        if not metadata:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": "File not found or not authorized"}
            )

        gridfs_file = gridfs.get(oid)
        file_content = gridfs_file.read()

        return StreamingResponse(
            io.BytesIO(file_content),
            media_type=metadata["content_type"],
            headers={"Content-Disposition": f"attachment; filename={metadata['fileName']}"}
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "Failed to retrieve file", "detail": str(e)}
        )

@router.put("/file/{file_id}/rename")
async def rename_file(
    file_id: str,
    new_file_name: str,
    current_user: Tuple[TokenPayload, str] = Depends(get_current_user),  # Updated to tuple
    gridfs: GridFS = Depends(get_gridfs),
    db: Database = Depends(get_db)
):
    try:
        token_payload, _ = current_user  # Extract TokenPayload from tuple, ignore token string
        try:
            oid = ObjectId(file_id)
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error": "Invalid file ID"}
            )

        metadata = db.files_metadata.find_one({"file_id": oid, "user_id": token_payload.user_id, "source": "user_uploaded"})  # Use token_payload.user_id
        if not metadata:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": "File not found or not authorized"}
            )

        if not validate_file_extension(new_file_name):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "Invalid file name extension",
                    "allowed_extensions": list(ALLOWED_EXTENSIONS),
                    "fileName": new_file_name
                }
            )

        db.files_metadata.update_one(
            {"file_id": oid},
            {"$set": {"fileName": new_file_name, "updated_at": datetime.utcnow()}}
        )
        gridfs_file = gridfs.get(oid)
        gridfs.put(
            gridfs_file.read(),
            _id=oid,
            filename=gridfs_file.filename,
            metadata={
                "user_id": token_payload.user_id,  # Use token_payload.user_id
                "file_type": metadata["file_type"],
                "curriculum": metadata.get("curriculum", ""),
                "class_level": metadata.get("class_level", ""),
                "subject": metadata.get("subject", ""),
                "uploaded_at": gridfs_file.metadata["uploaded_at"],
                "fileName": new_file_name,
                "source": "user_uploaded"
            }
        )
        gridfs.delete(oid)

        return {
            "message": "File renamed successfully",
            "file_id": file_id,
            "new_fileName": new_file_name
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "Failed to rename file", "detail": str(e)}
        )

@router.delete("/file/{file_id}")
async def delete_file(
    file_id: str,
    current_user: Tuple[TokenPayload, str] = Depends(get_current_user),  # Updated to tuple
    gridfs: GridFS = Depends(get_gridfs),
    db: Database = Depends(get_db)
):
    try:
        token_payload, _ = current_user  # Extract TokenPayload from tuple, ignore token string
        try:
            oid = ObjectId(file_id)
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error": "Invalid file ID"}
            )

        metadata = db.files_metadata.find_one({"file_id": oid, "user_id": token_payload.user_id, "source": "user_uploaded"})  # Use token_payload.user_id
        if not metadata:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": "File not found or not authorized"}
            )

        gridfs.delete(oid)
        db.files_metadata.delete_one({"file_id": oid})

        return {"message": "File deleted successfully", "file_id": file_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "Failed to delete file", "detail": str(e)}
        )