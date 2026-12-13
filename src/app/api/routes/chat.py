from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.api.deps import CurrentUser, DatabaseSession, RequestSettings, check_chat_budget
from app.schemas.chat import (
    MAX_CONVERSATION_ID,
    ChatRequest,
    ChatResponse,
    ConversationCreateResponse,
    ConversationListResponse,
    ConversationMessagesResponse,
    ConversationSummaryResponse,
    MessageResponse,
)
from app.services.agent_service import AgentService
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse, dependencies=[Depends(check_chat_budget)])
def chat(
    payload: ChatRequest,
    db: DatabaseSession,
    current_user: CurrentUser,
    settings: RequestSettings,
) -> ChatResponse:
    reply, conversation_id = AgentService(
        db, user_id=current_user.id, settings=settings
    ).handle_message(payload.message, payload.conversation_id)
    return ChatResponse(reply=reply, conversation_id=conversation_id)


@router.post("/conversations", response_model=ConversationCreateResponse)
def create_conversation(
    db: DatabaseSession, current_user: CurrentUser
) -> ConversationCreateResponse:
    service = ConversationService(db, user_id=current_user.id)
    conversation = service.create_conversation(title="New Conversation")
    return ConversationCreateResponse(conversation_id=conversation.id)


@router.get("/conversations", response_model=ConversationListResponse)
def list_conversations(db: DatabaseSession, current_user: CurrentUser) -> ConversationListResponse:
    service = ConversationService(db, user_id=current_user.id)
    return ConversationListResponse(
        conversations=[
            ConversationSummaryResponse.model_validate(item)
            for item in service.list_conversations()
        ]
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationMessagesResponse)
def get_conversation_messages(
    conversation_id: Annotated[int, Path(gt=0, le=MAX_CONVERSATION_ID)],
    db: DatabaseSession,
    current_user: CurrentUser,
) -> ConversationMessagesResponse:
    service = ConversationService(db, user_id=current_user.id)
    return ConversationMessagesResponse(
        conversation_id=conversation_id,
        messages=[
            MessageResponse.model_validate(item) for item in service.list_messages(conversation_id)
        ],
    )
