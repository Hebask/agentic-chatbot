from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DatabaseSession
from app.schemas.note import NoteCreate, NoteResponse
from app.services.note_service import NoteService

router = APIRouter(prefix="/notes", tags=["notes"])


@router.post("", response_model=NoteResponse)
def create_note(payload: NoteCreate, db: DatabaseSession, user: CurrentUser) -> NoteResponse:
    note = NoteService(db, user_id=user.id).save_note(
        content=payload.content,
        tags=payload.tags,
        is_important=payload.is_important,
    )
    return NoteResponse.model_validate(note)


@router.get("/search", response_model=list[NoteResponse])
def search_notes(
    q: Annotated[str, Query(min_length=1, max_length=255)],
    db: DatabaseSession,
    user: CurrentUser,
) -> list[NoteResponse]:
    notes = NoteService(db, user_id=user.id).search_notes(q)
    return [NoteResponse.model_validate(note) for note in notes]
