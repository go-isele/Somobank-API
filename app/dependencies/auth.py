from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader
from app.config import settings, Settings  # Import Settings class and singleton

api_key_header = APIKeyHeader(name="X-API-KEY", auto_error=False)

def get_api_key(x_api_key: str = Depends(api_key_header), settings: Settings = Depends(lambda: settings)):
    """Validate the API key from the X-API-KEY header against the configured API key."""
    if x_api_key != settings.api_key.get_secret_value():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API Key")
    return x_api_key