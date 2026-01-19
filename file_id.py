from pymongo import MongoClient
import secrets
from datetime import datetime

# Connect to MongoDB
client = MongoClient("mongodb://musolo:isele.musolo%401G@127.0.0.1:27017/galaxy?authSource=galaxy")
db = client["galaxy"]
collection = db["files_metadata"]

# Count total docs missing file_id
total_missing = collection.count_documents({"file_id": {"$exists": False}})
print(f"[{datetime.utcnow()}] Found {total_missing} documents missing file_id")

if total_missing == 0:
    print("✅ Nothing to backfill.")
else:
    updated = 0
    batch_size = 500  # adjustable

    cursor = collection.find(
        {"file_id": {"$exists": False}},
        no_cursor_timeout=True,
        batch_size=batch_size
    )

    try:
        for doc in cursor:
            # Generate 24-char hex string (like ObjectId)
            file_id = secrets.token_hex(12)  

            # Update doc with generated file_id
            collection.update_one(
                {"_id": doc["_id"]},
                {"$set": {"file_id": file_id}}
            )
            updated += 1

            # Print progress
            if updated % batch_size == 0:
                remaining = total_missing - updated
                print(
                    f"[{datetime.utcnow()}] Progress: {updated}/{total_missing} "
                    f"({(updated / total_missing) * 100:.2f}% done, {remaining} left)"
                )
    finally:
        cursor.close()

    print(f"\n✅ Backfill complete: {updated} documents updated with 24-char file_id")
