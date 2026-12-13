from typing import Any

from pydantic import ValidationError as InvalidArguments
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.models import Note, Task
from app.services.note_service import NoteService
from app.services.task_service import TaskService
from app.tools.definitions import (
    TOOL_DEFINITIONS,
    CreateTaskArguments,
    SaveNoteArguments,
    SearchNotesArguments,
    UpdateTaskArguments,
)

MAX_TOOL_ARGUMENT_CHARS = 8_192
MAX_TOOL_RESULTS = 20
MAX_TOOL_TEXT_CHARS = 600


class InvalidToolCall(Exception):
    pass


def task_result(task: Task) -> dict[str, Any]:
    return {
        "id": task.id,
        "title": task.title[:255],
        "description": task.description[:MAX_TOOL_TEXT_CHARS] if task.description else None,
        "status": task.status[:50],
        "created_at": task.created_at.isoformat(),
    }


def note_result(note: Note) -> dict[str, Any]:
    return {
        "id": note.id,
        "content": note.content[:MAX_TOOL_TEXT_CHARS],
        "tags": note.tags[:255] if note.tags else None,
        "is_important": note.is_important,
        "created_at": note.created_at.isoformat(),
    }


class ToolExecutor:
    def __init__(self, db: Session, *, user_id: int) -> None:
        self.task_service = TaskService(db, user_id=user_id)
        self.note_service = NoteService(db, user_id=user_id)

    def execute(self, tool_name: str, arguments: str) -> dict[str, Any]:
        definition = TOOL_DEFINITIONS.get(tool_name)
        if definition is None or len(arguments) > MAX_TOOL_ARGUMENT_CHARS:
            raise InvalidToolCall
        argument_model, _ = definition
        try:
            parsed = argument_model.model_validate_json(arguments)
        except InvalidArguments:
            raise InvalidToolCall from None

        result: dict[str, Any] = {"success": True, "tool": tool_name}
        if isinstance(parsed, CreateTaskArguments):
            result["task"] = task_result(
                self.task_service.create_task(title=parsed.title, description=parsed.description)
            )
        elif isinstance(parsed, UpdateTaskArguments):
            try:
                task = self.task_service.update_task_status(
                    task_id=parsed.task_id, status=parsed.status
                )
            except NotFoundError:
                return {"success": False, "tool": tool_name, "error": "Task unavailable."}
            result["task"] = task_result(task)
        elif isinstance(parsed, SaveNoteArguments):
            result["note"] = note_result(
                self.note_service.save_note(
                    content=parsed.content, tags=parsed.tags, is_important=parsed.is_important
                )
            )
        elif isinstance(parsed, SearchNotesArguments):
            notes = self.note_service.search_notes(parsed.query, limit=MAX_TOOL_RESULTS)
            result["notes"] = [note_result(note) for note in notes]
        else:
            tasks = self.task_service.list_tasks(limit=MAX_TOOL_RESULTS)
            result["tasks"] = [task_result(task) for task in tasks]

        return result
