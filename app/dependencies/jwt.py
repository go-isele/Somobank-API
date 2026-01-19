from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from pydantic import BaseModel
from datetime import datetime
from app.config import settings

# Configuration from settings
SECRET_KEY = settings.jwt_secret_key.get_secret_value()  # Use SecretStr's get_secret_value()
ALGORITHM = "HS256"  # Confirm this matches Django's JWT_AUTH['ALGORITHM']

# Pydantic model for token payload
class TokenPayload(BaseModel):
    token_type: str
    exp: int
    iat: int
    jti: str
    user_id: int

# HTTPBearer for extracting token
security = HTTPBearer()

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> tuple[TokenPayload, str]:
    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=["HS256"]
        )
        return TokenPayload(**payload), token  # ✅ Return both parsed user and raw token
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )