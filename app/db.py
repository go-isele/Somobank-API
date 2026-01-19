from pymongo import MongoClient
from gridfs import GridFS
from app.config import settings

# MongoDB client
client = MongoClient(settings.mongodb_uri.get_secret_value())
db = client[settings.mongodb_db_name]
gridfs = GridFS(db)  # For storing large files

def get_db():
    """Provide MongoDB database instance."""
    return db

def get_gridfs():
    """Provide GridFS instance for file storage."""
    return gridfs