import os
import re
import requests
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed

BUCKET_URL = "https://storage.googleapis.com/cbcexams_resources"
BASE_DIR = os.path.expanduser("~/somoai/app/data/cbc")
NS = {'s3': 'http://doc.s3.amazonaws.com/2006-03-01'}

# Subject patterns (regex-based)
SUBJECT_PATTERNS = {
    "english": r"\b(english|eng)\b",
    "kiswahili": r"\b(kiswahili|kisw)\b",
    "mathematics": r"\b(math|mathematics|mat)\b",
    "physics": r"\b(physics|phys)\b",
    "chemistry": r"\b(chemistry|chem)\b",
    "biology": r"\b(biology|bio)\b",
    "general_science": r"\b(science|sci)\b",
    "social_studies": r"\b(social|sst)\b",
    "cre": r"\b(cre|christian)\b",
    "ire": r"\b(ire|islamic)\b",
    "hre": r"\b(hre|hindu)\b",
    "agriculture": r"\b(agric|agriculture)\b",
    "home_science": r"\b(home\s?science|home)\b",
    "computer_studies": r"\b(computer|comp)\b",
    "creative_arts": r"\b(creative|art|drawing|music|drama|craft)\b"
}

# Category patterns (regex-based)
CATEGORY_PATTERNS = {
    "lesson_plans": r"\b(lesson.?plan|lpn)\b",
    "schemes": r"\b(scheme|sow|schemes)\b",
    "assessments": r"\b(assessment|exam|test|evaluation|quiz)\b",
    "notes": r"\b(note|summary|content)\b",
    "assignments": r"\b(assignment|homework)\b",
    "projects": r"\b(project|activity|task)\b",
    "past_papers": r"\b(kcpe|mock|paper|past)\b",
    "marking_schemes": r"\b(marking.?scheme|answer.?key|ms)\b",
}

# Create base directory
os.makedirs(BASE_DIR, exist_ok=True)


def match_patterns(text: str, pattern_map: dict, default="others") -> str:
    """Match filename against pattern map and return matched key"""
    for label, pattern in pattern_map.items():
        if re.search(pattern, text, re.IGNORECASE):
            return label
    return default


def list_bucket(continuation_token=None):
    params = {'list-type': '2'}
    if continuation_token:
        params['continuation-token'] = continuation_token

    response = requests.get(BUCKET_URL, params=params)
    response.raise_for_status()
    return ET.fromstring(response.text)


def fetch_all_keys():
    all_keys = []
    continuation_token = None

    while True:
        xml_root = list_bucket(continuation_token)

        keys = [content.find('s3:Key', NS).text for content in xml_root.findall('s3:Contents', NS)]
        all_keys.extend(keys)

        is_truncated = xml_root.find('s3:IsTruncated', NS).text.lower() == 'true'
        token_el = xml_root.find('s3:NextContinuationToken', NS)
        continuation_token = token_el.text if token_el is not None else None

        print(f"Fetched {len(keys)} keys, total so far {len(all_keys)}")

        if not is_truncated:
            break

    return all_keys


def download_file(key):
    try:
        filename = os.path.basename(key)
        filename_lower = filename.lower()

        subject = match_patterns(filename_lower, SUBJECT_PATTERNS)
        category = match_patterns(filename_lower, CATEGORY_PATTERNS)

        target_dir = os.path.join(BASE_DIR, subject, category)
        os.makedirs(target_dir, exist_ok=True)

        local_path = os.path.join(target_dir, filename)

        if os.path.exists(local_path):
            return f"Skipped {filename}"

        file_url = f"{BUCKET_URL}/{key}"
        response = requests.get(file_url, stream=True, timeout=60)
        response.raise_for_status()

        with open(local_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)

        return f"Downloaded {filename} -> {subject}/{category}/"
    except Exception as e:
        return f"Failed {key}: {e}"


def main():
    print("Fetching all file keys from bucket...")
    keys = fetch_all_keys()
    print(f"Total files found: {len(keys)}")

    max_workers = min(16, os.cpu_count() * 4)
    print(f"Starting multi-threaded download with {max_workers} workers...")

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(download_file, key) for key in keys]
        for future in as_completed(futures):
            print(future.result())

    print("All downloads completed!")


if __name__ == "__main__":
    main()
