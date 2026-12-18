from __future__ import annotations

from pydantic import BaseModel


class LoginRequest(BaseModel):
    username: str


class UserOut(BaseModel):
    id: str
    username: str
    display_name: str
    role: str
    tier_label: str
    api_token: str
