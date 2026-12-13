import pytest


def test_create_conversation(client, auth_headers) -> None:
    response = client.post(
        "/chat/conversations", json={"title": "Test Conversation"}, headers=auth_headers
    )
    assert response.status_code == 200
    assert isinstance(response.json()["conversation_id"], int)


def test_list_conversations(client, auth_headers) -> None:
    conversation = client.post("/chat/conversations", headers=auth_headers).json()

    response = client.get("/chat/conversations", headers=auth_headers)
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["conversations"]] == [
        conversation["conversation_id"]
    ]


def test_get_conversation_messages_empty(client, auth_headers) -> None:
    created = client.post("/chat/conversations", headers=auth_headers)
    conversation_id = created.json()["conversation_id"]

    response = client.get(f"/chat/conversations/{conversation_id}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {"conversation_id": conversation_id, "messages": []}


def test_chat_data_is_private_to_the_owner(client, auth_headers, register) -> None:
    conversation_id = client.post("/chat/conversations", headers=auth_headers).json()[
        "conversation_id"
    ]
    second = register(email="second@example.org")
    other_headers = {"Authorization": f"Bearer {second['token']['access_token']}"}

    assert client.get("/chat/conversations").status_code == 401
    assert client.get("/chat/conversations", headers=other_headers).json() == {"conversations": []}
    assert (
        client.get(f"/chat/conversations/{conversation_id}", headers=other_headers).status_code
        == 404
    )
    assert (
        client.post(
            "/chat",
            headers=other_headers,
            json={"message": "Read", "conversation_id": conversation_id},
        ).status_code
        == 404
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"message": "   "},
        {"message": "a" * 4001},
        {"message": "Read", "conversation_id": 0},
        {"message": "Read", "user_id": 1},
    ],
)
def test_chat_validates_payload_before_model_request(client, auth_headers, payload) -> None:
    assert client.post("/chat", headers=auth_headers, json=payload).status_code == 422


def test_chat_needs_a_configured_provider_but_conversations_do_not(client, auth_headers) -> None:
    response = client.post("/chat", headers=auth_headers, json={"message": "Say hello"})
    assert response.status_code == 503
    assert response.json() == {"detail": "Chat requires a configured model provider."}
    assert client.get("/chat/conversations", headers=auth_headers).json() == {"conversations": []}
