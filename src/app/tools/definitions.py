from typing import Literal

from openai.types.responses import FunctionToolParam
from pydantic import BaseModel, ConfigDict, Field


class ToolArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class CreateTaskArguments(ToolArguments):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=4000)


class UpdateTaskArguments(ToolArguments):
    task_id: int = Field(gt=0, le=2**63 - 1)
    status: Literal["pending", "in_progress", "completed"]


class SaveNoteArguments(ToolArguments):
    content: str = Field(min_length=1, max_length=4000)
    tags: str | None = Field(default=None, max_length=255)
    is_important: bool = False


class SearchNotesArguments(ToolArguments):
    query: str = Field(min_length=1, max_length=255)


TOOL_DEFINITIONS: dict[str, tuple[type[ToolArguments], str]] = {
    "create_task": (CreateTaskArguments, "Create a task with a title and optional description."),
    "list_tasks": (ToolArguments, "List up to 20 of the current user's tasks."),
    "update_task_status": (UpdateTaskArguments, "Update a task's status using its numeric ID."),
    "save_note": (SaveNoteArguments, "Save a note with optional tags and an importance flag."),
    "search_notes": (SearchNotesArguments, "Search up to 20 of the current user's notes."),
}

TOOLS: list[FunctionToolParam] = [
    {
        "type": "function",
        "name": name,
        "description": description,
        "parameters": model.model_json_schema(),
        "strict": False,
    }
    for name, (model, description) in TOOL_DEFINITIONS.items()
]
