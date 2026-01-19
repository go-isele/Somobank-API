import os
import re
import shutil
from collections import defaultdict

BASE_DIR = "/home/musolo/somoai/app/data/cbc"

SUBJECT_PATTERNS = [
    (r"physics", "physics"),
    (r"chemistry|chem(?!e)", "chemistry"),  # avoid scheme
    (r"biology|bio(?!\s*metrics)", "biology"),
    (r"mathematics|maths|math", "mathematics"),

    (r"english", "english"),
    (r"kiswahili", "kiswahili"),
    (r"arabic", "others"),

    (r"history", "social_studies"),
    (r"government|govt", "social_studies"),
    (r"geography", "social_studies"),
    (r"social studies|social", "social_studies"),

    (r"cre\b|christian religious education", "cre"),
    (r"ire\b|islamic religious education", "ire"),
    (r"hre\b|hindu religious education", "hre"),
    (r"religious", "cre"),

    (r"agric|agriculture", "agriculture"),
    (r"computer|ict", "computer_studies"),
    (r"home|home science", "home_science"),
    (r"art|music|craft|creative", "creative_arts"),
]

def normalize_filename(filename: str) -> str:
    """Lowercase and replace separators with spaces for better regex matching."""
    fname = filename.lower()
    fname = re.sub(r"[_\-&]+", " ", fname)
    return fname

def detect_subject(filename: str) -> str:
    """Detect subject folder based on normalized filename."""
    fname = normalize_filename(filename)

    # Avoid chemistry in 'scheme'
    fname = re.sub(r"schem", "scxem", fname)

    for pattern, folder in SUBJECT_PATTERNS:
        if re.search(pattern, fname):
            return folder
    return "others"

def sort_files(base_dir=BASE_DIR):
    moved_count = 0
    folder_count = defaultdict(int)

    for root, _, files in os.walk(base_dir):
        for file in files:
            old_path = os.path.join(root, file)
            subject = detect_subject(file)
            target_dir = os.path.join(base_dir, subject)
            os.makedirs(target_dir, exist_ok=True)

            new_path = os.path.join(target_dir, file)
            if old_path == new_path:
                continue

            print(f"Moving: {file} -> {subject}")
            shutil.move(old_path, new_path)
            moved_count += 1
            folder_count[subject] += 1

    print(f"\nSorting complete. {moved_count} files moved.")
    for folder, count in sorted(folder_count.items(), key=lambda x: x[1], reverse=True):
        print(f"  {folder}: {count} files")

if __name__ == "__main__":
    sort_files()
