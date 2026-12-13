from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_LEGACY_JWT_SECRET = "change_this_to_a_long_random_secret"


class Settings(BaseSettings):
    app_name: str = "Agentic Chatbot"
    app_env: str = "development"
    app_debug: bool = False
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8000, ge=1, le=65535)

    database_url: str = "sqlite:///./agentic_chatbot.db"

    openai_api_key: str = Field(default="", repr=False)
    openai_model: str = "gpt-5.4"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_timeout_seconds: float = Field(default=30, gt=0, le=120)

    jwt_secret_key: str = Field(default="", repr=False)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=60, ge=1, le=1440)
    auth_rate_limit_per_minute: int = Field(default=30, ge=1, le=1000)
    chat_rate_limit_per_minute: int = Field(default=30, ge=1, le=1000)
    chat_rate_limit_per_user_per_minute: int = Field(default=10, ge=1, le=1000)

    agent_system_prompt: str = (
        "You are an agentic assistant. "
        "When useful, call tools to help the user complete actions. "
        "Be concise, accurate, and action-oriented."
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    def validate_runtime(self) -> None:
        minimum_length = int(self.jwt_algorithm[2:]) // 8
        if (
            len(self.jwt_secret_key.strip().encode()) < minimum_length
            or self.jwt_secret_key.strip() == _LEGACY_JWT_SECRET
        ):
            raise ValueError(
                f"JWT_SECRET_KEY must contain at least {minimum_length} bytes of runtime secret."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
