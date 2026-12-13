from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Task
from app.repositories import validate_user_id


class TaskRepository:
    def __init__(self, db: Session, *, user_id: int) -> None:
        validate_user_id(user_id)
        self.db = db
        self.user_id = user_id

    def create(self, title: str, description: str | None = None) -> Task:
        task = Task(user_id=self.user_id, title=title, description=description)
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        return task

    def list_tasks(self, status: str | None = None, *, limit: int | None = None) -> list[Task]:
        query = select(Task).where(Task.user_id == self.user_id)
        if status is not None:
            query = query.where(Task.status == status)
        query = query.order_by(Task.created_at.desc(), Task.id.desc()).limit(limit)
        return list(self.db.scalars(query))

    def update_status(self, task_id: int, status: str) -> Task | None:
        task = self.db.scalar(select(Task).where(Task.id == task_id, Task.user_id == self.user_id))
        if task is None:
            return None
        task.status = status
        self.db.commit()
        self.db.refresh(task)
        return task
