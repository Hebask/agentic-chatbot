from collections.abc import Callable, Iterator
from pathlib import Path
from secrets import token_urlsafe
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        jwt_secret_key=token_urlsafe(48),
        openai_api_key="",
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def register(client: TestClient) -> Callable[..., dict[str, Any]]:
    def create_member(
        email: str = "member@example.com",
        password: str | None = None,
    ) -> dict[str, Any]:
        response = client.post(
            "/auth/register",
            json={
                "email": email,
                "password": password or token_urlsafe(18),
                "full_name": "Synthetic Member",
            },
        )
        assert response.status_code == 200, response.text
        return response.json()

    return create_member


@pytest.fixture
def auth_headers(register: Callable[..., dict[str, Any]]) -> dict[str, str]:
    return {"Authorization": f"Bearer {register()['token']['access_token']}"}
