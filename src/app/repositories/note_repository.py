from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import Note
from app.repositories import validate_user_id


class NoteRepository:
    def __init__(self, db: Session, *, user_id: int) -> None:
        validate_user_id(user_id)
        self.db = db
        self.user_id = user_id

    def create(self, content: str, tags: str | None = None, is_important: bool = False) -> Note:
        note = Note(user_id=self.user_id, content=content, tags=tags, is_important=is_important)
        self.db.add(note)
        self.db.commit()
        self.db.refresh(note)
        return note

    def search(self, query: str, *, limit: int | None = None) -> list[Note]:
        statement = (
            select(Note)
            .where(
                Note.user_id == self.user_id,
                or_(
                    Note.content.icontains(query, autoescape=True),
                    Note.tags.icontains(query, autoescape=True),
                ),
            )
            .order_by(Note.created_at.desc(), Note.id.desc())
            .limit(limit)
        )
        return list(self.db.scalars(statement))
