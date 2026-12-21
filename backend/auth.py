import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, create_engine, desc
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from starlette.middleware.base import BaseHTTPMiddleware


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    picture: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_login_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AnalysisEvent(Base):
    __tablename__ = "analysis_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


def _database_url():
    value = os.getenv("DATABASE_URL", "").strip()
    if value.startswith("postgres://"):
        value = value.replace("postgres://", "postgresql+psycopg://", 1)
    elif value.startswith("postgresql://"):
        value = value.replace("postgresql://", "postgresql+psycopg://", 1)
    return value


DATABASE_URL = _database_url()
engine = create_engine(DATABASE_URL, pool_pre_ping=True) if DATABASE_URL else None
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False) if engine else None
router = APIRouter(prefix="/auth", tags=["authentication"])


def _ensure_database():
    if engine is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured.")
    Base.metadata.create_all(bind=engine)


def _jwt_secret():
    secret = os.getenv("APP_JWT_SECRET", "").strip()
    if len(secret) < 32:
        raise HTTPException(status_code=503, detail="APP_JWT_SECRET must be configured with at least 32 characters.")
    return secret


def _public_user(user):
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "picture": user.picture,
    }


@router.post("/google")
def google_login(payload: dict):
    _ensure_database()
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    credential = payload.get("credential")
    if not client_id or not credential:
        raise HTTPException(status_code=400, detail="Google sign-in is not configured.")
    try:
        claims = id_token.verify_oauth2_token(
            credential, google_requests.Request(), audience=client_id
        )
    except Exception:
        raise HTTPException(status_code=401, detail="Google credential is invalid or expired.")
    email = (claims.get("email") or "").strip().lower()
    if not email or not claims.get("email_verified"):
        raise HTTPException(status_code=403, detail="A verified Google email address is required.")

    with SessionLocal() as db:
        user = db.get(User, claims["sub"])
        now = datetime.now(timezone.utc)
        if user is None:
            user = User(
                id=claims["sub"],
                email=email,
                name=claims.get("name", ""),
                picture=claims.get("picture"),
                created_at=now,
                last_login_at=now,
            )
            db.add(user)
        else:
            user.email = email
            user.name = claims.get("name", user.name)
            user.picture = claims.get("picture", user.picture)
            user.last_login_at = now
        db.commit()
        db.refresh(user)
        profile = _public_user(user)

    token = jwt.encode(
        {"sub": profile["id"], "exp": datetime.now(timezone.utc) + timedelta(hours=8)},
        _jwt_secret(),
        algorithm="HS256",
    )
    return {"access_token": token, "token_type": "bearer", "user": profile}


class AuthMiddleware(BaseHTTPMiddleware):
    PUBLIC_PATHS = {"/", "/health", "/docs", "/openapi.json", "/redoc", "/auth/google}

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in self.PUBLIC_PATHS or path.startswith("/docs/") or request.method == "OPTIONS:
            return await call_next(request)

        header = request.headers.get("authorization", "")
        if not header.lower().startswith("bearer "):
            return JSONResponse({"detail": "Please sign in with Google to continue."}, status_code=401)
        try:
            claims = jwt.decode(header.split(" ", 1)[1], _jwt_secret(), algorithms=["HS256"])
        except Exception:
            return JSONResponse({"detail": "Your session is invalid or expired. Please sign in again."}, status_code=401)

        request.state.user_id = claims["sub"]
        response = await call_next(request)

        if response.status_code < 400 and (
            path.startswith("/analyze") or path.startswith("/agent/") or path.startswith("/ask")
        ):
            try:
                _ensure_database()
                with SessionLocal() as db:
                    db.add(AnalysisEvent(user_id=claims["sub"], action=path))
                    db.commit()
            except Exception:
                # A history write must not turn a successful analysis into a failed response.
                pass
        return response


@router.get("/me")
def current_user(request: Request):
    _ensure_database()
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None:
            raise HTTPException(status_code=401, detail="User account not found.")
        return {"user": _public_user(user)}


@router.get("/history")
def analysis_history(request: Request):
    _ensure_database()
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    with SessionLocal() as db:
        rows = db.query(AnalysisEvent).filter(
            AnalysisEvent.user_id == user_id
        ).order_by(desc(AnalysisEvent.created_at)).limit(50).all()
        return {
            "history": [
                {"action": row.action, "created_at": row.created_at.isoformat()}
                for row in rows
            ]
        }
