import json
from typing import Literal, cast

from openai.types.responses import ResponseInputItemParam, ResponseInputParam
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ValidationError
from app.schemas.chat import MAX_MESSAGE_CHARS
from app.services.conversation_service import ConversationService
from app.services.llm_service import LLMService, ProviderError
from app.tools.executor import InvalidToolCall, ToolExecutor

MAX_PRIOR_MESSAGES = 15
MAX_TOOL_ROUNDS = 5
STOPPED_REPLY = "The agent stopped after reaching the maximum tool-iteration limit."


class AgentService:
    def __init__(self, db: Session, *, user_id: int, settings: Settings) -> None:
        self.settings = settings
        self.tool_executor = ToolExecutor(db, user_id=user_id)
        self.conversation_service = ConversationService(db, user_id=user_id)

    def handle_message(self, message: str, conversation_id: int | None = None) -> tuple[str, int]:
        message = message.strip()
        if not 0 < len(message) <= MAX_MESSAGE_CHARS:
            raise ValidationError("Message length is outside the supported range.")
        if conversation_id is not None:
            self.conversation_service.get_conversation(conversation_id)

        with LLMService(self.settings) as llm:
            if conversation_id is None:
                conversation = self.conversation_service.create_conversation(title=message[:50])
                conversation_id = conversation.id
            history = self.conversation_service.list_messages(
                conversation_id, limit=MAX_PRIOR_MESSAGES
            )
            items: ResponseInputParam = [
                {
                    "role": cast(Literal["user", "assistant"], entry.role),
                    "content": entry.content[:MAX_MESSAGE_CHARS],
                }
                for entry in history
                if entry.role in ("user", "assistant")
            ]
            self.conversation_service.add_user_message(conversation_id, message)
            items.append({"role": "user", "content": message})
            reply = self._reply(llm, items)
            self.conversation_service.add_assistant_message(conversation_id, reply)
            return reply, conversation_id

    def _reply(self, llm: LLMService, items: ResponseInputParam) -> str:
        seen_call_ids: set[str] = set()
        for round_number in range(MAX_TOOL_ROUNDS + 1):
            response = llm.respond(items)
            calls = [item for item in response.output if item.type == "function_call"]
            if not calls:
                text = response.output_text.strip()
                if not text:
                    raise ProviderError
                return text
            if round_number == MAX_TOOL_ROUNDS:
                return STOPPED_REPLY

            if len(calls) != 1:
                raise ProviderError
            call = calls[0]
            if (
                not isinstance(call.call_id, str)
                or not call.call_id
                or call.call_id in seen_call_ids
                or not isinstance(call.name, str)
                or not isinstance(call.arguments, str)
            ):
                raise ProviderError
            seen_call_ids.add(call.call_id)
            try:
                result = self.tool_executor.execute(call.name, call.arguments)
            except InvalidToolCall:
                raise ProviderError from None

            items.extend(
                cast(ResponseInputItemParam, item.model_dump(mode="json", exclude_none=True))
                for item in response.output
            )
            items.append(
                {
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": json.dumps(result),
                }
            )

        return STOPPED_REPLY
