from collections.abc import Generator
from typing import Annotated, cast

from fastapi import Depends, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.exceptions import UnauthorizedError
from app.core.rate_limit import RateLimiter
from app.db.models import User
from app.services.auth_service import AuthService

_bearer = HTTPBearer(auto_error=False, scheme_name="BearerAuth")


def get_db(request: Request) -> Generator[Session, None, None]:
    session_factory = cast(sessionmaker[Session], request.app.state.session_factory)
    with session_factory() as db:
        yield db


def get_request_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


DatabaseSession = Annotated[Session, Depends(get_db)]
RequestSettings = Annotated[Settings, Depends(get_request_settings)]


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(_bearer)],
    db: DatabaseSession,
    settings: RequestSettings,
) -> User:
    if credentials is None:
        raise UnauthorizedError("A bearer token is required")

    auth_service = AuthService(db, settings)
    user_id = auth_service.decode_access_token(credentials.credentials)
    return auth_service.get_user_by_id(user_id)


CurrentUser = Annotated[User, Depends(get_current_user)]


def check_auth_budget(request: Request) -> None:
    limiter = cast(RateLimiter, request.app.state.auth_limiter)
    limiter.check()


def check_chat_budget(request: Request, user: CurrentUser) -> None:
    limiter = cast(RateLimiter, request.app.state.chat_limiter)
    limiter.check(user.id)
