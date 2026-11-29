import re
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 12

# In-memory rate limiter (per IP + route bucket)
_rate_buckets: Dict[str, deque] = defaultdict(deque)


def rate_limit(bucket: str, max_requests: int = 30, window_seconds: int = 60):
    async def _limiter(request: Request):
        client_ip = request.client.host if request.client else "unknown"
        key = f"{bucket}:{client_ip}"
        now = time.time()
        q = _rate_buckets[key]
        while q and q[0] < now - window_seconds:
            q.popleft()
        if len(q) >= max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please wait a moment and try again.",
            )
        q.append(now)

    return _limiter


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    return jwt.encode(to_encode, settings.APP_SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Dict[str, Any]:
    secrets_to_try = [settings.APP_SECRET_KEY]
    if settings.SUPABASE_JWT_SECRET:
        secrets_to_try.insert(0, settings.SUPABASE_JWT_SECRET)

    last_err = None
    for secret in secrets_to_try:
        try:
            payload = jwt.decode(
                token,
                secret,
                algorithms=[ALGORITHM],
                options={"verify_aud": False},
            )
            return payload
        except JWTError as exc:
            last_err = exc
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired session token. Please sign in again.",
    ) from last_err


# --- Sensitive Data Masking ---
_AADHAAR_RE = re.compile(r"\b(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})\b")
_PAN_RE = re.compile(r"\b([A-Z]{5})(\d{4})([A-Z])\b")
_PASSPORT_RE = re.compile(r"\b([A-Z])(\d{4})(\d{3})\b")


def mask_aadhaar(value: str) -> str:
    cleaned = re.sub(r"[\s-]", "", value)
    if len(cleaned) >= 4:
        return f"XXXX-XXXX-{cleaned[-4:]}"
    return "XXXX-XXXX-XXXX"


def mask_pan(value: str) -> str:
    v = value.strip().upper()
    if len(v) == 10:
        return f"XXXXX{v[5:]}"
    return "XXXXXXXXXX"


def mask_passport(value: str) -> str:
    v = value.strip().upper()
    if len(v) >= 4:
        return f"XXXXX{v[-3:]}"
    return "XXXXXXXX"


def redact_sensitive_text(text: str) -> str:
    if not text:
        return ""
    redacted = _AADHAAR_RE.sub(lambda m: f"XXXX-XXXX-{m.group(3)}", text)
    redacted = _PAN_RE.sub(lambda m: f"XXXXX{m.group(2)}{m.group(3)}", redacted)
    redacted = _PASSPORT_RE.sub(lambda m: f"XXXXX{m.group(3)}", redacted)
    return redacted


# --- Auth Dependencies ---
async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Dict[str, Any]:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    payload = decode_token(credentials.credentials)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload.",
        )
    # Fetch fresh user record from repository to enforce current role/approval status
    from app.services.store import store

    profile = store.get_profile(user_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User profile not found.",
        )
    return profile


async def require_approved_staff(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user.get("role") not in ("staff", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff access required.",
        )
    if user.get("role") == "staff":
        from app.services.store import store

        staff = store.get_staff_profile(user["id"])
        if not staff or staff.get("approval_status") != "approved":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your staff account is pending administrator approval.",
            )
    return user


async def require_admin(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return user
