from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Iterable, Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.database import get_db
from app.db.models import User

settings = get_settings()
security = HTTPBearer(auto_error=False)

VALID_ROLES = ("coordinator", "field_crew", "nrw_analyst", "admin")


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt, hex_digest = stored_hash.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        candidate = hash_password(password, salt)
        return hmac.compare_digest(candidate, stored_hash)
    except ValueError:
        return False


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.username,
        "role": user.role,
        "crew_id": user.crew_id,
        "full_name": user.full_name,
        "is_demo": user.is_demo,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token.")


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    payload = decode_access_token(credentials.credentials)
    username = payload.get("sub")
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account not found.")
    return user


def require_roles(allowed_roles: Iterable[str]):
    allowed = set(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' is not authorized for this action. Required: {sorted(allowed)}.",
            )
        return current_user

    return _checker


DEMO_ACCOUNTS = [
    {
        "username": "coordinator",
        "email": "coordinator@hydrocommand.demo",
        "full_name": "Control Room Coordinator",
        "role": "coordinator",
        "password": "demo-coordinator-2026",
        "crew_id": None,
        "default_route": "/coordinator/dashboard",
    },
    {
        "username": "crew_night_1",
        "email": "crew.n1@hydrocommand.demo",
        "full_name": "Night Acoustic Crew 1 Lead",
        "role": "field_crew",
        "password": "demo-crew-2026",
        "crew_id": "CREW-N1",
        "default_route": "/crew/tasks",
    },
    {
        "username": "crew_night_2",
        "email": "crew.n2@hydrocommand.demo",
        "full_name": "Night Repair Crew 1 Lead",
        "role": "field_crew",
        "password": "demo-crew2-2026",
        "crew_id": "CREW-N2",
        "default_route": "/crew/tasks",
    },
    {
        "username": "analyst",
        "email": "analyst@hydrocommand.demo",
        "full_name": "NRW Water Loss Analyst",
        "role": "nrw_analyst",
        "password": "demo-analyst-2026",
        "crew_id": None,
        "default_route": "/analyst/analytics",
    },
    {
        "username": "admin",
        "email": "admin@hydrocommand.demo",
        "full_name": "System Administrator",
        "role": "admin",
        "password": "demo-admin-2026",
        "crew_id": None,
        "default_route": "/admin/health",
    },
]


def seed_demo_users(db: Session) -> None:
    if not settings.enable_demo_accounts:
        return
    from app.db.models import Crew

    existing_crews = {c.crew_id for c in db.query(Crew.crew_id).all()}
    for acc in DEMO_ACCOUNTS:
        existing = db.query(User).filter(User.username == acc["username"]).first()
        crew_id = acc["crew_id"] if acc["crew_id"] in existing_crews else None
        if not existing:
            db.add(
                User(
                    username=acc["username"],
                    email=acc["email"],
                    full_name=acc["full_name"],
                    role=acc["role"],
                    password_hash=hash_password(acc["password"]),
                    crew_id=crew_id,
                    is_demo=True,
                )
            )
        elif crew_id and existing.crew_id != crew_id:
            existing.crew_id = crew_id
    db.commit()
