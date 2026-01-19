from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import StreamingResponse, FileResponse
from app.dependencies.jwt import get_current_user, TokenPayload
from app.db import get_gridfs, get_db
from gridfs import GridFS
from pymongo.database import Database
from enum import Enum
from bson import ObjectId
import io
import os
import logging

router = APIRouter(
    tags=["Materials"]
)
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


LOCAL_STORAGE_ROOT = "/home/musolo/somoai/app/data"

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
    GRADE_9 = "grade_9"
    FORM_1 = "form_1"
    FORM_2 = "form_2"
    FORM_3 = "form_3"
    FORM_4 = "form_4"
    OTHER = "other"


def normalize_subject_name(subject: str) -> str:
    return subject.strip().lower().replace(" ", "_")


@router.get("/pastpapers")
async def list_past_papers(
    current_user: TokenPayload = Depends(get_current_user),
    db: Database = Depends(get_db),
    curriculum: Curriculum | None = Query(None, description="Filter by curriculum"),
    class_level: ClassLevel | None = Query(None, description="Filter by class level"),
    subject: str | None = Query(None, description="Filter by subject"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=200, description="Number of items per page"),
):
    try:
        query = {"source": {"$in": ["system_cloud", "local_storage"]}}
        if curriculum:
            query["curriculum"] = curriculum.value
        if class_level:
            query["class_level"] = class_level.value
        if subject:
            query["subject"] = normalize_subject_name(subject)

        skip_count = (page - 1) * page_size
        total_count = db.files_metadata.count_documents(query)

        files = db.files_metadata.find(query)\
            .skip(skip_count)\
            .limit(page_size)\
            .sort("uploaded_at", -1)

        file_list = [
            {
                "file_id": str(file.get("file_id", "")),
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
            "message": "Past papers retrieved successfully",
            "files": file_list,
            "count": len(file_list),
            "total": total_count,
            "page": page,
            "pages": (total_count + page_size - 1) // page_size
        }

    except Exception as e:
        logger.error(f"Error retrieving past papers: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "Failed to retrieve past papers", "detail": str(e)}
        )


@router.get("/download/{file_id}")
async def download_file(
    file_id: str,
    current_user: TokenPayload = Depends(get_current_user),
    gridfs: GridFS = Depends(get_gridfs),
    db: Database = Depends(get_db)
):
    try:
        # Query for file_id as both ObjectId and string
        query = {"$or": [
            {"file_id": ObjectId(file_id)} if ObjectId.is_valid(file_id) else {},
            {"file_id": file_id}
        ]}
        logger.info(f"Querying files_metadata with: {query}")
        metadata = db.files_metadata.find_one(query)
        logger.info(f"Metadata for file_id {file_id}: {metadata}")

        if not metadata:
            logger.warning(f"Metadata not found for file_id: {file_id}")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": "File not found"})

        if metadata.get("source") == "system_cloud":
            gridfs_id = metadata.get("file_id")
            logger.info(f"File source is system_cloud. GridFS ID: {gridfs_id}")
            try:
                if not isinstance(gridfs_id, ObjectId):
                    gridfs_id = ObjectId(gridfs_id)
                gridfs_file = gridfs.get(gridfs_id)
                file_content = gridfs_file.read()
                logger.info(f"Successfully retrieved file from GridFS: {metadata['fileName']}")
                # Use temporary file for FileResponse
                with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(metadata['fileName'])[1]) as temp_file:
                    temp_file.write(file_content)
                    temp_file_path = temp_file.name
                return FileResponse(
                    path=temp_file_path,
                    media_type=metadata["content_type"],
                    filename=metadata["fileName"],
                    headers={"Content-Disposition": f"attachment; filename={metadata['fileName']}"}
                )
            except Exception as gridfs_error:
                logger.error(f"Error retrieving file {gridfs_id} from GridFS: {str(gridfs_error)}")
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": "File not found in GridFS"})
            finally:
                # Clean up temporary file
                if 'temp_file_path' in locals() and os.path.exists(temp_file_path):
                    try:
                        os.unlink(temp_file_path)
                        logger.info(f"Cleaned up temporary file: {temp_file_path}")
                    except Exception as e:
                        logger.error(f"Failed to clean up temporary file {temp_file_path}: {str(e)}")

        elif metadata.get("source") == "local_storage":
            logger.info("File source is local_storage.")
            logger.info(f"Raw metadata file_path: {metadata['file_path']}")
            # Prepend curriculum directory for CBC files
            file_path_prefix = "cbc" if metadata.get("curriculum") == "cbc" else ""
            file_path = os.path.normpath(os.path.join(
                LOCAL_STORAGE_ROOT,
                file_path_prefix,
                metadata['file_path'].strip('/\\')
            ))
            logger.info(f"Reconstructed local file path: {file_path}")
            
            try:
                if not os.path.exists(file_path):
                    logger.error(f"Local file does not exist at path: {file_path}")
                    raise FileNotFoundError(f"File not found at {file_path}")
                if not os.access(file_path, os.R_OK):
                    logger.error(f"No read permission for file: {file_path}")
                    raise PermissionError(f"No read permission for {file_path}")
                
                logger.info(f"Successfully found local file: {metadata['fileName']}")
                # return FileResponse(
                #     path=file_path,
                #     media_type=metadata["content_type"],
                #     filename=metadata["fileName"],
                #     headers={"Content-Disposition": f"attachment; filename={metadata['fileName']}"}
                # )
                file_size = os.path.getsize(file_path)
                logger.info(f"Serving file {metadata['fileName']} with size {file_size} bytes")
                return FileResponse(
                    path=file_path,
                    media_type=metadata["content_type"],
                    filename=metadata["fileName"],
                    headers={
                        "Content-Disposition": f"attachment; filename={metadata['fileName']}",
                        "Content-Length": str(file_size)
                    }
                )
            except FileNotFoundError as e:
                logger.error(f"FileNotFoundError: {str(e)}")
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": f"Local file missing: {str(e)}"})
            except PermissionError as e:
                logger.error(f"PermissionError: {str(e)}")
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail={"error": f"Permission denied for file: {str(e)}"})
            except Exception as e:
                logger.error(f"Unexpected error accessing file {file_path}: {str(e)}")
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail={"error": f"Failed to access file: {str(e)}"})

        else:
            logger.warning(f"File {file_id} has an invalid source: {metadata.get('source')}")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"error": "Invalid file source specified."})

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"An unexpected error occurred for file_id {file_id}: {str(e)}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail={"error": "Failed to download file", "detail": str(e)})
    
@router.get("/search-files")
async def search_files(
    current_user: TokenPayload = Depends(get_current_user),
    db: Database = Depends(get_db),
    curriculum: Curriculum | None = Query(None, description="Filter by curriculum"),
    class_level: ClassLevel | None = Query(None, description="Filter by class level"),
    subject: str | None = Query(None, description="Filter by subject"),
    file_type: str | None = Query(None, description="Filter by file type"),
    keyword: str | None = Query(None, description="Search keyword"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=200, description="Number of items per page"),
):
    try:
        query = {"source": {"$in": ["system_cloud", "local_storage"]}}
        if curriculum:
            query["curriculum"] = curriculum.value
        if class_level:
            query["class_level"] = class_level.value
        if subject:
            query["subject"] = normalize_subject_name(subject)
        if file_type:
            query["file_type"] = file_type.lower()
        if keyword:
            query["$or"] = [
                {"filename": {"$regex": keyword, "$options": "i"}},
                {"fileName": {"$regex": keyword, "$options": "i"}}
            ]

        skip_count = (page - 1) * page_size
        total_count = db.files_metadata.count_documents(query)

        files = db.files_metadata.find(query)\
            .skip(skip_count)\
            .limit(page_size)\
            .sort("uploaded_at", -1)

        file_list = [
            {
                "file_id": str(file.get("file_id", "")),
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
            "message": "Search completed successfully",
            "files": file_list,
            "count": len(file_list),
            "total": total_count,
            "page": page,
            "pages": (total_count + page_size - 1) // page_size
        }

    except Exception as e:
        logger.error(f"Error searching files: {str(e)}")
        raise HTTPException(status_code=500, detail={"error": "Failed to search files", "detail": str(e)})
