"""Authentication routes."""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models import User
from backend.auth import authenticate_user, create_access_token, create_user, get_user_by_email, require_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str
    username: str
    password: str
    full_name: str
    company: str | None = None
    role: str = "buyer"
    country: str | None = None


@router.post("/register")
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    existing = await get_user_by_email(db, req.email)
    if existing:
        raise HTTPException(400, "Email already registered")
    user = await create_user(db, req.email, req.username, req.password,
                             req.full_name, req.company, req.role, req.country)
    await db.commit()
    return {
        "message": "User registered",
        "user_id": user.id,
        "btc_address": user.btc_address,
        "public_key": user.public_key,
        "demo_private_key": getattr(user, "_demo_private_key", None),
        "warning": "Store private key securely — shown once only.",
    }


@router.post("/token")
async def login(form: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    user = await authenticate_user(db, form.username, form.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token({"sub": user.id})
    return {"access_token": token, "token_type": "bearer", "user_id": user.id, "role": user.role}


@router.get("/me")
async def me(user: User = Depends(require_user)):
    return {"id": user.id, "email": user.email, "username": user.username,
            "full_name": user.full_name, "company": user.company, "role": user.role,
            "btc_address": user.btc_address, "public_key": user.public_key}
