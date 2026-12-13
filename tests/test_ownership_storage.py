from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.init_db import init_db
from app.db.models import Conversation, Message, Note, Task, User
from app.services.conversation_service import ConversationService
from app.services.note_service import NoteService
from app.services.task_service import TaskService


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Session]:
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    init_db(engine)
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


def add_user(db: Session, label: str) -> int:
    user = User(
        email=f"{label}@example.invalid",
        full_name="Synthetic User",
        hashed_password="synthetic-password-record",
    )
    db.add(user)
    db.commit()
    return user.id


def test_conversations_and_messages_are_isolated(db: Session) -> None:
    owner = ConversationService(db, user_id=add_user(db, "conversation-owner"))
    another = ConversationService(db, user_id=add_user(db, "conversation-reader"))

    conversation_id = owner.create_conversation("Synthetic conversation").id
    owner.add_user_message(conversation_id, "First fixture")
    owner.add_assistant_message(conversation_id, "Second fixture")
    owner.add_user_message(conversation_id, "Third fixture")

    assert another.list_conversations() == []
    with pytest.raises(NotFoundError):
        another.list_messages(conversation_id)
    with pytest.raises(NotFoundError):
        another.add_user_message(conversation_id, "Unrelated user write")
    assert [msg.content for msg in owner.list_messages(conversation_id, limit=2)] == [
        "Second fixture",
        "Third fixture",
    ]
    assert len(owner.list_messages(conversation_id)) == 3


def test_tasks_and_filtered_updates_are_isolated(db: Session) -> None:
    owner = TaskService(db, user_id=add_user(db, "task-owner"))
    another = TaskService(db, user_id=add_user(db, "task-reader"))
    task_id = owner.create_task("Synthetic task").id

    assert another.list_tasks("pending") == []
    with pytest.raises(NotFoundError):
        another.update_task_status(task_id, "completed")
    assert owner.list_tasks(limit=1)[0].status == "pending"
    assert owner.update_task_status(task_id, "completed").status == "completed"


def test_note_search_is_owned_bounded_and_literal(db: Session) -> None:
    owner = NoteService(db, user_id=add_user(db, "note-owner"))
    another = NoteService(db, user_id=add_user(db, "note-reader"))
    owner.save_note("Sample measured 100 percent")
    expected_id = owner.save_note("Sample measured 100%").id
    another.save_note("Another sample measured 100%")

    assert [note.id for note in owner.search_notes("100%")] == [expected_id]
    assert [note.id for note in owner.search_notes("sample", limit=1)] == [expected_id]


def test_migration_preserves_legacy_rows_without_sharing_them(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    try:
        with engine.begin() as connection:
            legacy_statements = (
                """
                CREATE TABLE conversations (
                    id INTEGER PRIMARY KEY, title TEXT NOT NULL, created_at DATETIME NOT NULL
                )
                """,
                """
                CREATE TABLE messages (
                    id INTEGER PRIMARY KEY, conversation_id INTEGER REFERENCES conversations(id),
                    role TEXT NOT NULL, content TEXT NOT NULL, created_at DATETIME NOT NULL
                )
                """,
                """
                CREATE TABLE notes (
                    id INTEGER PRIMARY KEY, title TEXT, content TEXT NOT NULL, tags TEXT,
                    is_important BOOLEAN NOT NULL, created_at DATETIME NOT NULL
                )
                """,
                """
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT,
                    status TEXT NOT NULL, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL
                )
                """,
                "INSERT INTO conversations VALUES (1, 'Legacy', '2026-01-01T00:00:00')",
                "INSERT INTO messages VALUES (1, 1, 'user', 'Legacy', '2026-01-01T00:00:00')",
                "INSERT INTO notes VALUES (1, NULL, 'Legacy', NULL, 0, '2026-01-01T00:00:00')",
                """
                INSERT INTO tasks VALUES (
                    1, 'Legacy', NULL, 'pending', '2026-01-01T00:00:00', '2026-01-01T00:00:00'
                )
                """,
            )
            for statement in legacy_statements:
                connection.exec_driver_sql(statement)

        with ThreadPoolExecutor(max_workers=2) as workers:
            first = workers.submit(init_db, engine)
            second = workers.submit(init_db, engine)
            first.result()
            second.result()

        for name in ("conversations", "notes", "tasks"):
            assert any(
                index["column_names"] == ["user_id", "created_at", "id"]
                for index in inspect(engine).get_indexes(name)
            )

        with Session(engine) as session:
            conversation = session.get(Conversation, 1)
            note = session.get(Note, 1)
            task = session.get(Task, 1)
            message = session.get(Message, 1)
            assert conversation is not None and conversation.user_id is None
            assert note is not None and note.user_id is None
            assert task is not None and task.user_id is None
            assert message is not None and message.content == "Legacy"

            user_id = add_user(session, "new-account")
            owner_conversations = ConversationService(session, user_id=user_id)
            assert owner_conversations.list_conversations() == []
            with pytest.raises(NotFoundError):
                owner_conversations.list_messages(1)
            assert NoteService(session, user_id=user_id).search_notes("Legacy") == []
            assert TaskService(session, user_id=user_id).list_tasks() == []
    finally:
        engine.dispose()
