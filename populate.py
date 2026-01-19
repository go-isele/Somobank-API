import os
import re
from datetime import datetime
import mimetypes
from pymongo import MongoClient

# MongoDB connection
client = MongoClient("mongodb://musolo:isele.musolo%401G@127.0.0.1:27017/galaxy?authSource=galaxy")
db = client["galaxy"]

# Target collection (same as your API)
collection = db["files_metadata"]

# Allowed file types
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".png", ".jpg", ".jpeg"}

BASE_DIR = "/home/musolo/somoai/app/data/cbc"

def normalize_subject_name(subject: str) -> str:
    """Normalize subject name for consistent storage."""
    return subject.strip().lower().replace(" ", "_")

def infer_class_level(filename: str) -> str:
    """Infer class level from filename."""
    filename_lower = filename.lower()

    # Forms
    for i in range(1, 5):
        if f"form {i}" in filename_lower or f"form-{i}" in filename_lower or f"f{i}" in filename_lower:
            return f"form_{i}"

    # Grades / Standards
    for i in range(1, 10):
        if f"grade {i}" in filename_lower or f"grade-{i}" in filename_lower or f"std {i}" in filename_lower:
            return f"grade_{i}"

    return "other"

def infer_file_type(filename: str) -> str:
    """Infer file type from filename."""
    filename_lower = filename.lower()
    if "marking scheme" in filename_lower or "ms" in filename_lower:
        return "marking_scheme"
    elif any(x in filename_lower for x in ["exam", "paper", "qp", "pp"]):
        return "exam"
    elif "worksheet" in filename_lower:
        return "worksheet"
    elif "notes" in filename_lower:
        return "notes"
    elif "scheme" in filename_lower:
        return "scheme_of_work"
    elif "mock" in filename_lower:
        return "mock"
    elif "cat" in filename_lower:
        return "cat"
    elif "question bank" in filename_lower or "question-bank" in filename_lower:
        return "question_bank"
    return "resource"

def populate_file_metadata_refs(base_dir=BASE_DIR, curriculum="cbc"):
    inserted = 0
    skipped = 0

    for subject_folder in os.listdir(base_dir):
        subject_path = os.path.join(base_dir, subject_folder)
        if not os.path.isdir(subject_path):
            continue

        subject = normalize_subject_name(subject_folder)

        for root, _, files in os.walk(subject_path):
            for filename in files:
                file_path = os.path.join(root, filename)
                ext = os.path.splitext(filename)[1].lower()
                if ext not in ALLOWED_EXTENSIONS:
                    continue

                rel_path = os.path.relpath(file_path, base_dir)
                class_level = infer_class_level(filename)
                file_type = infer_file_type(filename)
                mime_type, _ = mimetypes.guess_type(file_path)
                content_type = mime_type or "application/octet-stream"

                # Check for duplicates
                existing = collection.find_one({
                    "filename": filename,
                    "subject": subject,
                    "curriculum": curriculum
                })
                if existing:
                    skipped += 1
                    continue

                doc = {
                    "filename": filename,
                    "fileName": filename,  # display name
                    "file_type": file_type,
                    "curriculum": curriculum,
                    "class_level": class_level,
                    "subject": subject,
                    "uploaded_at": datetime.utcnow(),
                    "content_type": content_type,
                    "source": "local_storage",
                    "file_path": rel_path  # relative reference
                }

                collection.insert_one(doc)
                inserted += 1
                print(f"Inserted: {filename} -> {subject} ({class_level}, {file_type})")

    print(f"\nPopulation complete: {inserted} inserted, {skipped} skipped.")

if __name__ == "__main__":
    populate_file_metadata_refs()
