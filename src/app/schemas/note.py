from datetime import datetime

from pydantic import BaseModel, Field


class NoteCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    tags: str | None = Field(default=None, max_length=255)
    is_important: bool = False


class NoteResponse(BaseModel):
    id: int
    content: str
    tags: str | None
    is_important: bool
    created_at: datetime

    model_config = {"from_attributes": True}
