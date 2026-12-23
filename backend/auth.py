import os
import secrets
from typing import Optional
from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

load_dotenv()

KEY = os.getenv("GATEWAY_API_KEY")

security = HTTPBearer(auto_error=False)


def verify(s: str) -> bool:
    return bool(KEY) and secrets.compare_digest(s, KEY)


def require_api_key(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Missing API key"
        )

    if not verify(credentials.credentials):
        raise HTTPException(
            status_code=401,
            detail="Invalid API key"
        )

    return True