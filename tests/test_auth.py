from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pwdlib.hashers.bcrypt import BcryptHasher
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import Settings
from app.core.rate_limit import RateLimiter
from app.db.models import User
from app.db.session import build_engine
from app.main import create_app


def test_register_and_login_preserve_the_response(client: TestClient, register: Callable) -> None:
    password = token_urlsafe(18)
    created = register(email="Sample@Example.com", password=password)
    assert created["user"]["email"] == "sample@example.com"
    assert "hashed_password" not in created["user"]
    assert created["token"]["token_type"] == "bearer"

    response = client.post(
        "/auth/login", json={"email": " SAMPLE@example.com ", "password": password}
    )
    assert response.status_code == 200
    assert response.json()["user"]["id"] == created["user"]["id"]


def test_register_rejects_duplicate_mail_case_and_bad_password(
    client: TestClient, register
) -> None:
    register(email="Member@example.com")
    response = client.post(
        "/auth/register",
        json={
            "email": " MEMBER@example.com ",
            "password": token_urlsafe(18),
            "full_name": "Synthetic Duplicate",
        },
    )
    assert response.status_code == 400
    bad_value = "short-test"
    response = client.post(
        "/auth/register",
        json={
            "email": "second@example.com",
            "password": bad_value,
            "full_name": "Synthetic Member",
        },
    )
    assert response.status_code == 422
    assert bad_value not in response.text


def test_wrong_password_and_missing_account_return_same_response(
    client: TestClient, register: Callable
) -> None:
    register()
    password = token_urlsafe(18)
    wrong = client.post("/auth/login", json={"email": "member@example.com", "password": password})
    missing = client.post(
        "/auth/login", json={"email": "missing@example.com", "password": password}
    )
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json() == missing.json() == {"detail": "Invalid email or password"}
    assert wrong.headers["WWW-Authenticate"] == "Bearer"


def test_legacy_bcrypt_password_is_upgraded(client: TestClient) -> None:
    application = client.app
    assert isinstance(application, FastAPI)
    # Simulate a password previously accepted by the six-character registration policy.
    password = token_urlsafe(6)
    with application.state.session_factory() as db:
        db.add(
            User(
                email="legacy@example.com",
                full_name="Legacy Member",
                hashed_password=BcryptHasher(rounds=4).hash(password),
                is_active=True,
            )
        )
        db.commit()

    response = client.post(
        "/auth/login", json={"email": "legacy@example.com", "password": password}
    )
    assert response.status_code == 200
    user_id = response.json()["user"]["id"]

    with application.state.session_factory() as db:
        stored = db.scalar(select(User).where(User.id == user_id))
        assert stored is not None
        assert stored.hashed_password.startswith("$argon2id$")


@pytest.mark.parametrize(
    ("subject", "expired", "issuer"),
    [
        ("1", True, "agentic-chatbot"),
        ("1", False, "other-app"),
        ("not-an-account", False, "agentic-chatbot"),
    ],
)
def test_bad_signed_tokens_are_rejected(
    client: TestClient, settings: Settings, subject: str, expired: bool, issuer: str
) -> None:
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": subject,
            "iss": issuer,
            "iat": now - timedelta(minutes=2),
            "exp": now + timedelta(minutes=-1 if expired else 1),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    response = client.get("/tasks", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_active_user_is_required_each_time(client: TestClient, register: Callable) -> None:
    created = register()
    header = {"Authorization": f"Bearer {created['token']['access_token']}"}
    assert client.get("/tasks", headers=header).status_code == 200
    application = client.app
    assert isinstance(application, FastAPI)
    with application.state.session_factory() as db:
        user = db.get(User, created["user"]["id"])
        assert user is not None
        user.is_active = False
        db.commit()
    assert client.get("/tasks", headers=header).status_code == 401


def test_startup_rejects_missing_jwt_key(settings: Settings) -> None:
    application = create_app(settings.model_copy(update={"jwt_secret_key": ""}))
    assert "/auth/login" in application.openapi()["paths"]
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"), TestClient(application):
        pass


def test_auth_budget_is_enforced(settings: Settings) -> None:
    application = create_app(settings.model_copy(update={"auth_rate_limit_per_minute": 1}))
    payload = {"email": "missing@example.com", "password": token_urlsafe(18)}
    with TestClient(application) as client:
        assert client.post("/auth/login", json=payload).status_code == 401
        denied = client.post("/auth/login", json=payload)
    assert denied.status_code == 429
    assert 1 <= int(denied.headers["Retry-After"]) <= 60


def test_auth_budget_expires() -> None:
    from fastapi import HTTPException

    now = 0.0
    limiter = RateLimiter(1, lambda: now)
    limiter.check()
    with pytest.raises(HTTPException) as raised:
        limiter.check()
    assert raised.value.status_code == 429
    now = 60
    limiter.check()


def test_chat_budget_scopes_users_and_caps_the_process() -> None:
    from fastapi import HTTPException

    now = 0.0
    limiter = RateLimiter(2, lambda: now, per_user_limit=1)
    limiter.check(user_id=1)
    with pytest.raises(HTTPException) as account_denial:
        limiter.check(user_id=1)
    assert account_denial.value.status_code == 429
    limiter.check(user_id=2)
    with pytest.raises(HTTPException) as process_denial:
        limiter.check(user_id=3)
    assert process_denial.value.status_code == 429
    now = 60
    limiter.check(user_id=3)
    assert limiter.per_user_counts == {3: 1}


def test_readiness_checks_the_database(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json() == {"status": "ready"}
    application = client.app
    assert isinstance(application, FastAPI)
    empty_database = build_engine("sqlite://")

    def use_empty_database() -> Iterator[Session]:
        with Session(empty_database) as db:
            yield db

    application.dependency_overrides[get_db] = use_empty_database
    try:
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "not_ready"}
        assert client.get("/health").status_code == 200
    finally:
        del application.dependency_overrides[get_db]
        empty_database.dispose()
