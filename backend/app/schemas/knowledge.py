from __future__ import annotations

from pydantic import BaseModel, Field


class DocumentUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=200)
    title: str = Field(..., min_length=1, max_length=200)
    category: str = "policy"
    content: str = Field(..., min_length=10)


class ThresholdUpdateRequest(BaseModel):
    threshold: float = Field(..., ge=0.05, le=0.95)


class UserMemoryUpdateRequest(BaseModel):
    category: str = "preference"
    fact_text: str = Field(..., min_length=2, max_length=1000)


class UserMemoryCreateRequest(BaseModel):
    user_id: str
    category: str = "preference"
    fact_text: str = Field(..., min_length=2, max_length=1000)


class PromptTemplateUpdateRequest(BaseModel):
    intent_key: str
    prompt_text: str = Field(..., min_length=10)


class KbSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    top_k: int = 4
