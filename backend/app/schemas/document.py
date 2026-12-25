from pydantic import BaseModel, Field
from typing import Any

class FieldValue(BaseModel):
    value: Any = None
    confidence: float = Field(ge=0, le=1)
    source: str = "rule"
    page: int | None = None
    masked: bool = False

class ReviewUpdate(BaseModel):
    status: str
    fields: dict[str, Any] | None = None
    notes: str = ""
