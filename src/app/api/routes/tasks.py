from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DatabaseSession
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdateStatus
from app.services.task_service import TaskService

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", response_model=TaskResponse)
def create_task(payload: TaskCreate, db: DatabaseSession, user: CurrentUser) -> TaskResponse:
    task = TaskService(db, user_id=user.id).create_task(payload.title, payload.description)
    return TaskResponse.model_validate(task)


@router.get("", response_model=list[TaskResponse])
def list_tasks(
    db: DatabaseSession,
    user: CurrentUser,
    status: Annotated[str | None, Query(max_length=50)] = None,
) -> list[TaskResponse]:
    tasks = TaskService(db, user_id=user.id).list_tasks(status=status)
    return [TaskResponse.model_validate(task) for task in tasks]


@router.patch("/{task_id}/status", response_model=TaskResponse)
def update_task_status(
    task_id: int,
    payload: TaskUpdateStatus,
    db: DatabaseSession,
    user: CurrentUser,
) -> TaskResponse:
    task = TaskService(db, user_id=user.id).update_task_status(task_id, payload.status)
    return TaskResponse.model_validate(task)
