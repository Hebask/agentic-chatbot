import json
from secrets import token_urlsafe

import httpx
import pytest
from openai import OpenAI

from app.services import agent_service
from app.services.llm_service import LLMService


def function_call(name, arguments, *, call_id="call_1"):
    return {
        "type": "function_call",
        "id": f"fc_{call_id}",
        "call_id": call_id,
        "name": name,
        "arguments": arguments,
        "status": "completed",
    }


def message(text):
    return {
        "type": "message",
        "id": "msg_result",
        "role": "assistant",
        "status": "completed",
        "content": [{"type": "output_text", "text": text, "annotations": []}],
    }


def function_result(request):
    return json.loads(request["input"][-1]["output"])


@pytest.fixture
def install_provider(monkeypatch):
    def install(*outputs):
        requests = []

        def handle(request):
            assert request.method == "POST"
            assert request.url.path == "/v1/responses"
            offset = len(requests)
            requests.append(json.loads(request.content))
            outcome = outputs[offset]
            if isinstance(outcome, httpx.Response):
                return outcome
            return httpx.Response(
                200,
                json={
                    "id": f"resp_{offset}",
                    "object": "response",
                    "created_at": 0.0,
                    "model": "synthetic-provider-model",
                    "status": "completed",
                    "output": outcome,
                },
            )

        def create_llm(settings):
            transport = httpx.MockTransport(handle)
            client = OpenAI(
                api_key=token_urlsafe(32),
                base_url="https://example.invalid/v1",
                http_client=httpx.Client(transport=transport),
                max_retries=0,
            )
            return LLMService(settings, client=client)

        monkeypatch.setattr(agent_service, "LLMService", create_llm)
        return requests

    return install


def test_chat_advertises_tools_and_persists_tool_result(install_provider, client, auth_headers):
    call = function_call("create_task", '{"title":"submit assignment"}')
    reasoning = {
        "type": "reasoning",
        "id": "rs_synthetic",
        "summary": [],
        "encrypted_content": "synthetic-opaque-reasoning",
    }
    requests = install_provider([reasoning, call], [message("I created the task.")])

    result = client.post("/chat", json={"message": "Create a task"}, headers=auth_headers)
    assert result.status_code == 200
    data = result.json()
    assert data["reply"] == "I created the task."
    assert isinstance(data["conversation_id"], int)

    initial, continuation = requests
    assert {tool["name"] for tool in initial["tools"]} == {
        "create_task",
        "list_tasks",
        "update_task_status",
        "save_note",
        "search_notes",
    }
    assert initial["instructions"]
    assert initial["parallel_tool_calls"] is False
    assert initial["store"] is False
    assert initial["include"] == ["reasoning.encrypted_content"]
    assert initial["input"] == [{"role": "user", "content": "Create a task"}]
    assert "previous_response_id" not in continuation
    assert continuation["store"] is False
    assert continuation["input"][:3] == [*initial["input"], reasoning, call]
    assert continuation["input"][-1]["type"] == "function_call_output"
    assert continuation["input"][-1]["call_id"] == "call_1"
    assert function_result(continuation)["task"]["title"] == "submit assignment"

    tasks = client.get("/tasks", headers=auth_headers).json()
    assert [task["title"] for task in tasks] == ["submit assignment"]
    saved = client.get(
        f"/chat/conversations/{data['conversation_id']}", headers=auth_headers
    ).json()["messages"]
    assert [(item["role"], item["content"]) for item in saved] == [
        ("user", "Create a task"),
        ("assistant", "I created the task."),
    ]


def test_chat_carries_only_recent_history(install_provider, client, auth_headers):
    requests = install_provider(*([message("A response")] for _ in range(9)))
    chat_id = None
    for index in range(9):
        result = client.post(
            "/chat",
            headers=auth_headers,
            json={"message": f"message {index}", "conversation_id": chat_id},
        )
        assert result.status_code == 200
        chat_id = result.json()["conversation_id"]

    assert len(requests[0]["input"]) == 1
    bounded = requests[-1]["input"]
    assert len(bounded) == 16
    assert bounded[0] == {"role": "assistant", "content": "A response"}
    assert bounded[-1] == {"role": "user", "content": "message 8"}
    saved = client.get(f"/chat/conversations/{chat_id}", headers=auth_headers)
    assert len(saved.json()["messages"]) == 18


def test_chat_cannot_change_another_users_task(install_provider, client, auth_headers, register):
    someone = register(email="another@example.org")
    other_headers = {"Authorization": f"Bearer {someone['token']['access_token']}"}
    private_task = client.post(
        "/tasks", json={"title": "Private task"}, headers=other_headers
    ).json()
    arguments = json.dumps({"task_id": private_task["id"], "status": "completed"})
    requests = install_provider(
        [function_call("update_task_status", arguments)],
        [message("That task is unavailable.")],
    )

    result = client.post("/chat", json={"message": "Update a task"}, headers=auth_headers)
    assert result.status_code == 200
    assert function_result(requests[-1]) == {
        "success": False,
        "tool": "update_task_status",
        "error": "Task unavailable.",
    }
    assert client.get("/tasks", headers=auth_headers).json() == []
    assert client.get("/tasks", headers=other_headers).json()[0]["status"] == "pending"


def test_chat_lists_a_bounded_number_of_tasks(install_provider, client, auth_headers):
    for number in range(21):
        task = client.post("/tasks", headers=auth_headers, json={"title": f"Task {number}"})
        assert task.status_code == 200
    requests = install_provider([function_call("list_tasks", "{}")], [message("Here are tasks.")])

    response = client.post("/chat", json={"message": "List my tasks"}, headers=auth_headers)
    assert response.status_code == 200
    assert len(function_result(requests[-1])["tasks"]) == 20


def test_chat_saves_and_searches_notes_in_the_current_account(
    install_provider, client, auth_headers, register
):
    other = register(email="researcher@example.org")
    other_headers = {"Authorization": f"Bearer {other['token']['access_token']}"}
    assert (
        client.post(
            "/notes", json={"content": "Focus on private research"}, headers=other_headers
        ).status_code
        == 200
    )
    note = "Focus on " + ("writing " * 90).strip()
    requests = install_provider(
        [function_call("save_note", json.dumps({"content": note, "is_important": True}))],
        [function_call("search_notes", '{"query":"focus"}', call_id="call_2")],
        [message("I saved and found the note.")],
    )

    response = client.post("/chat", json={"message": "Save and find my note"}, headers=auth_headers)
    assert response.status_code == 200
    pushed_note = function_result(requests[1])["note"]
    assert pushed_note["content"] == note[:600]
    assert pushed_note["is_important"] is True
    assert function_result(requests[2])["notes"] == [pushed_note]
    persisted = client.get("/notes/search", params={"q": "focus"}, headers=auth_headers).json()
    assert [item["content"] for item in persisted] == [note]


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("create_task", "{malformed payload}"),
        ("create_task", '{"title":"Task","user_id":1}'),
        ("update_task_status", '{"task_id":"1","status":"completed"}'),
        ("unknown_tool", "{}"),
    ],
)
def test_chat_rejects_invalid_model_tool_arguments(
    install_provider, client, auth_headers, name, arguments
):
    requests = install_provider([function_call(name, arguments)])
    result = client.post("/chat", json={"message": "Create a task"}, headers=auth_headers)
    assert result.status_code == 502
    assert result.json() == {"detail": "The model provider could not complete the chat."}
    assert len(requests) == 1
    assert client.get("/tasks", headers=auth_headers).json() == []


def test_chat_does_not_repeat_a_tool_call_in_one_request(install_provider, client, auth_headers):
    call = function_call("create_task", '{"title":"One task"}')
    requests = install_provider([call], [call])

    result = client.post("/chat", json={"message": "Create a task"}, headers=auth_headers)
    assert result.status_code == 502
    assert len(requests) == 2
    tasks = client.get("/tasks", headers=auth_headers).json()
    assert [item["title"] for item in tasks] == ["One task"]


def test_chat_stops_at_tool_budget(install_provider, client, auth_headers):
    requests = install_provider(
        *(
            [function_call("create_task", json.dumps({"title": f"Task {i}"}), call_id=f"call_{i}")]
            for i in range(6)
        )
    )
    result = client.post("/chat", json={"message": "Create many tasks"}, headers=auth_headers)

    assert result.status_code == 200
    assert result.json()["reply"] == agent_service.STOPPED_REPLY
    assert len(requests) == 6
    tasks = client.get("/tasks", headers=auth_headers).json()
    assert {item["title"] for item in tasks} == {f"Task {i}" for i in range(5)}


def test_chat_sanitizes_provider_failure(install_provider, client, auth_headers, caplog):
    marker = "synthetic private upstream content"
    requests = install_provider(httpx.Response(500, json={"error": {"message": marker}}))

    response = client.post("/chat", json={"message": marker}, headers=auth_headers)
    assert response.status_code == 502
    assert marker not in response.text
    assert marker not in caplog.text
    assert len(requests) == 1
