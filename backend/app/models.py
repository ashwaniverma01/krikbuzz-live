from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=4, max_length=128)
    name: str = Field(min_length=1, max_length=80)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserPublic(BaseModel):
    id: str
    email: str
    name: str
    role: Literal["fan", "admin"]


class AuthResponse(BaseModel):
    token: str
    user: UserPublic


class PredictionRequest(BaseModel):
    innings: int = Field(ge=1, le=2)
    over: int = Field(ge=1)
    bucket: Literal["0-5", "6-10", "11+"]


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=400)


class SimulateRequest(BaseModel):
    count: int = Field(default=1, ge=1, le=30)
    action: Optional[Literal["ball", "reset"]] = "ball"
