from types import TracebackType
from typing import Self

from openai import OpenAI, OpenAIError
from openai.types.responses import Response, ResponseInputParam

from app.core.config import Settings
from app.core.exceptions import AppException
from app.tools.definitions import TOOLS

MAX_OUTPUT_TOKENS = 1600


class ProviderError(AppException):
    def __init__(self) -> None:
        super().__init__("The model provider could not complete the chat.", status_code=502)


class LLMService:
    def __init__(self, settings: Settings, *, client: OpenAI | None = None) -> None:
        if client is None and not settings.openai_api_key:
            raise AppException("Chat requires a configured model provider.", status_code=503)
        self.client = client or OpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            timeout=settings.openai_timeout_seconds,
            max_retries=0,
        )
        self.model = settings.openai_model
        self.system_prompt = settings.agent_system_prompt

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.client.close()

    def respond(self, items: ResponseInputParam) -> Response:
        try:
            response = self.client.responses.create(
                model=self.model,
                instructions=self.system_prompt,
                input=items,
                tools=TOOLS,
                parallel_tool_calls=False,
                store=False,
                include=["reasoning.encrypted_content"],
                max_output_tokens=MAX_OUTPUT_TOKENS,
            )
        except (OpenAIError, ValueError):
            raise ProviderError from None
        if (
            not isinstance(response, Response)
            or response.status != "completed"
            or not isinstance(response.output, list)
        ):
            raise ProviderError
        return response
