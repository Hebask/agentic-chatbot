from fastapi import APIRouter, Depends

from app.api.deps import DatabaseSession, RequestSettings, check_auth_budget
from app.schemas.auth import (
    AuthResponse,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(check_auth_budget)])


@router.post("/register", response_model=AuthResponse)
def register(
    payload: UserRegisterRequest, db: DatabaseSession, settings: RequestSettings
) -> AuthResponse:
    auth = AuthService(db, settings)
    user = auth.register_user(payload)
    return AuthResponse(
        user=UserResponse.model_validate(user),
        token=TokenResponse(access_token=auth.create_access_token(user)),
    )


@router.post("/login", response_model=AuthResponse)
def login(
    payload: UserLoginRequest, db: DatabaseSession, settings: RequestSettings
) -> AuthResponse:
    auth = AuthService(db, settings)
    user = auth.authenticate_user(payload)
    return AuthResponse(
        user=UserResponse.model_validate(user),
        token=TokenResponse(access_token=auth.create_access_token(user)),
    )
