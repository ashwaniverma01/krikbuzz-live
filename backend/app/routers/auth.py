from __future__ import annotations

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import create_access_token, get_current_user, hash_password, verify_password
from app.db import get_pool
from app.models import AuthResponse, LoginRequest, SignupRequest, UserPublic

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(body: SignupRequest) -> AuthResponse:
    pool = get_pool()
    pw_hash = hash_password(body.password)
    try:
        row = await pool.fetchrow(
            """
            INSERT INTO users (email, password_hash, name, role)
            VALUES ($1, $2, $3, 'fan')
            RETURNING id, email, name, role
            """,
            body.email.lower().strip(),
            pw_hash,
            body.name.strip(),
        )
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = UserPublic(
        id=str(row["id"]),
        email=row["email"],
        name=row["name"],
        role=row["role"],
    )
    return AuthResponse(token=create_access_token(user), user=user)


@router.post("/login", response_model=AuthResponse)
async def login(body: LoginRequest) -> AuthResponse:
    pool = get_pool()
    row = await pool.fetchrow(
        """
        SELECT id, email, password_hash, name, role
        FROM users
        WHERE email = $1
        """,
        body.email.lower().strip(),
    )
    if row is None or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    user = UserPublic(
        id=str(row["id"]),
        email=row["email"],
        name=row["name"],
        role=row["role"],
    )
    return AuthResponse(token=create_access_token(user), user=user)


@router.get("/me", response_model=UserPublic)
async def me(user: UserPublic = Depends(get_current_user)) -> UserPublic:
    return user
