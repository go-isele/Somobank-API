from pymongo import MongoClient
from gridfs import GridFS
import os
from datetime import datetime
import re
import mimetypes

# MongoDB connection
client = MongoClient("mongodb://musolo:isele.musolo%401G@127.0.0.1:27017/galaxy?authSource=galaxy")
db = client["galaxy"]
gridfs = GridFS(db)

# Define allowed file types and categories
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".png", ".jpg", ".jpeg"}

def normalize_subject_name(subject: str) -> str:
    """Normalize subject name for consistent storage."""
    return subject.strip().lower().replace(" ", "_")

def infer_class_level(filename: str) -> str:
    """Infer class level from filename."""
    filename_lower = filename.lower()
    if "form 1" in filename_lower or "form-1" in filename_lower:
        return "form_1"
    elif "form 2" in filename_lower or "form-2" in filename_lower:
        return "form_2"
    elif "form 3" in filename_lower or "form-3" in filename_lower:
        return "form_3"
    elif "form 4" in filename_lower or "form-4" in filename_lower:
        return "form_4"
    elif "grade 1" in filename_lower or "grade-1" in filename_lower:
        return "grade_1"
    elif "grade 2" in filename_lower or "grade-2" in filename_lower:
        return "grade_2"
    elif "grade 3" in filename_lower or "grade-3" in filename_lower:
        return "grade_3"
    elif "grade 4" in filename_lower or "grade-4" in filename_lower:
        return "grade_4"
    elif "grade 5" in filename_lower or "grade-5" in filename_lower:
        return "grade_5"
    elif "grade 6" in filename_lower or "grade-6" in filename_lower:
        return "grade_6"
    elif "grade 7" in filename_lower or "grade-7" in filename_lower:
        return "grade_7"
    elif "grade 8" in filename_lower or "grade-8" in filename_lower:
        return "grade_8"
    return "other"

def infer_file_type(filename: str) -> str:
    """Infer file type from filename."""
    filename_lower = filename.lower()
    if "kcse" in filename_lower:
        return "kcse"
    elif "mock" in filename_lower:
        return "mock"
    elif "cat" in filename_lower:
        return "cat"
    elif "worksheet" in filename_lower:
        return "worksheet"
    elif "notes" in filename_lower:
        return "notes"
    elif "question bank" in filename_lower or "question-bank" in filename_lower:
        return "question_bank"
    return "kcse"  # Default for platform files

def upload_platform_file(file_path: str, curriculum: str, subject: str):
    """Upload a platform file to GridFS with inferred metadata."""
    if not os.path.isfile(file_path):
        print(f"File not found: {file_path}")
        return

    filename = os.path.basename(file_path)
    if not any(filename.lower().endswith(ext) for ext in ALLOWED_EXTENSIONS):
        print(f"Skipping invalid file type: {filename}")
        return

    display_name = filename
    normalized_subject = normalize_subject_name(subject)
    class_level = infer_class_level(filename)
    file_type = infer_file_type(filename)
    mime_type, _ = mimetypes.guess_type(file_path)
    content_type = mime_type or "application/octet-stream"

    with open(file_path, "rb") as file:
        file_id = gridfs.put(
            file,
            filename=filename,
            metadata={
                "file_type": file_type,
                "curriculum": curriculum,
                "class_level": class_level,
                "subject": normalized_subject,
                "uploaded_at": datetime.utcnow(),
                "fileName": display_name,
                "source": "system_cloud"
            }
        )

    metadata = {
        "file_id": file_id,
        "filename": filename,
        "fileName": display_name,
        "file_type": file_type,
        "curriculum": curriculum,
        "class_level": class_level,
        "subject": normalized_subject,
        "uploaded_at": datetime.utcnow(),
        "content_type": content_type,
        "source": "system_cloud"
    }
    db.files_metadata.insert_one(metadata)
    print(f"Uploaded file: {file_id}, {display_name}, {curriculum}, {class_level}, {normalized_subject}")

def upload_all_platform_files(data_dir: str = "app/data"):
    """Upload all files from curriculum-based directory structure."""
    data_path = os.path.abspath(data_dir)
    if not os.path.exists(data_path):
        print(f"Data directory not found: {data_path}")
        return

    for curriculum_dir in os.listdir(data_path):
        curriculum_path = os.path.join(data_path, curriculum_dir)
        if not os.path.isdir(curriculum_path):
            continue

        curriculum = curriculum_dir.lower()  # e.g., kcse, cbc
        for subject_dir in os.listdir(curriculum_path):
            subject_path = os.path.join(curriculum_path, subject_dir)
            if not os.path.isdir(subject_path):
                continue

            subject = subject_dir
            for root, _, files in os.walk(subject_path):
                for filename in files:
                    file_path = os.path.join(root, filename)
                    upload_platform_file(file_path, curriculum, subject)

if __name__ == "__main__":
    upload_all_platform_files()