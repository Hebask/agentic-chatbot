from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.db.models import Task
from app.repositories.task_repository import TaskRepository


class TaskService:
    ALLOWED_STATUSES = {"pending", "in_progress", "completed"}

    def __init__(self, db: Session, *, user_id: int) -> None:
        self.repo = TaskRepository(db, user_id=user_id)

    def create_task(self, title: str, description: str | None = None) -> Task:
        cleaned_title = title.strip()
        if not cleaned_title:
            raise ValidationError("Task title cannot be empty")
        return self.repo.create(title=cleaned_title, description=description)

    def list_tasks(self, status: str | None = None, *, limit: int | None = None) -> list[Task]:
        normalized_status = self._normalize_status(status) if status is not None else None
        return self.repo.list_tasks(normalized_status, limit=limit)

    def update_task_status(self, task_id: int, status: str) -> Task:
        task = self.repo.update_status(task_id, self._normalize_status(status))
        if task is None:
            raise NotFoundError(f"Task with id {task_id} not found")
        return task

    def _normalize_status(self, status: str) -> str:
        normalized = status.strip().lower()
        if normalized not in self.ALLOWED_STATUSES:
            allowed = ", ".join(sorted(self.ALLOWED_STATUSES))
            raise ValidationError(f"Task status must match one of {allowed}.")
        return normalized
