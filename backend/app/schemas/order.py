from __future__ import annotations

from pydantic import BaseModel


class OrderOut(BaseModel):
    id: str
    user_id: str
    product_name: str
    category: str
    amount: float
    status: str
    purchased_at: str
    days_since_purchase: int
    within_7day_refund: bool
    notes: str = ""
