from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.models import Conversation, Message
from app.repositories import validate_user_id


class ConversationRepository:
    def __init__(self, db: Session, *, user_id: int) -> None:
        validate_user_id(user_id)
        self.db = db
        self.user_id = user_id

    def create_conversation(self, title: str | None = None) -> Conversation:
        conversation = Conversation(user_id=self.user_id, title=title or "New Conversation")
        self.db.add(conversation)
        self.db.commit()
        self.db.refresh(conversation)
        return conversation

    def get_conversation(self, conversation_id: int) -> Conversation | None:
        return self.db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id, Conversation.user_id == self.user_id
            )
        )

    def list_conversations(self) -> list[Conversation]:
        query = (
            select(Conversation)
            .where(Conversation.user_id == self.user_id)
            .order_by(Conversation.created_at.desc(), Conversation.id.desc())
        )
        return list(self.db.scalars(query))

    def add_message(self, conversation_id: int, role: str, content: str) -> Message:
        if self.get_conversation(conversation_id) is None:
            raise NotFoundError(f"Conversation with id {conversation_id} not found")
        message = Message(conversation_id=conversation_id, role=role, content=content)
        self.db.add(message)
        self.db.commit()
        self.db.refresh(message)
        return message

    def list_messages(self, conversation_id: int, *, limit: int | None = None) -> list[Message]:
        query = (
            select(Message)
            .join(Conversation)
            .where(
                Message.conversation_id == conversation_id,
                Conversation.user_id == self.user_id,
            )
        )
        if limit is None:
            return list(self.db.scalars(query.order_by(Message.created_at, Message.id)))
        recent = query.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit)
        return list(reversed(self.db.scalars(recent).all()))
