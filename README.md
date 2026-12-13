# Agentic Task and Knowledge Chatbot

[![CI](https://github.com/Hebask/agentic-chatbot/actions/workflows/ci.yml/badge.svg)](https://github.com/Hebask/agentic-chatbot/actions/workflows/ci.yml)
[![v0.1.0 test coverage 95%](https://img.shields.io/badge/v0.1.0_test_coverage-95%25-green)](https://github.com/Hebask/agentic-chatbot/actions/workflows/ci.yml)

A FastAPI backend that turns conversational requests into task updates and saved notes. It keeps conversation history in SQLite so a user can return to a previous chat or manage their data through the API.

The assistant uses the OpenAI Responses API to select from five typed tools. The backend validates tool arguments and checks record ownership before running an action. Authenticated users can also create tasks, search notes, and read their conversation history directly.

## Architecture

```mermaid
flowchart LR
    client["API client"]
    api["FastAPI routes"]
    auth["JWT authentication"]
    agent["Conversation service and agent"]
    provider["OpenAI Responses API"]
    tools["Validated task and note tools"]
    data[("SQLite via SQLAlchemy")]

    client --> api
    api --> auth
    auth --> agent
    auth --> tools
    agent --> provider
    provider --> agent
    agent --> tools
    agent --> data
    tools --> data
```

FastAPI and Pydantic define the HTTP contract. SQLAlchemy stores user accounts, conversations, tasks, and notes. Docker Compose runs the API with a persistent SQLite volume. [Architecture and request flow](docs/architecture.md)

## Run locally

Create an environment file in the repository and generate a unique JWT signing key.

```bash
cp .env.example .env
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Set `JWT_SECRET_KEY` in `.env` to the generated value. Set `OPENAI_API_KEY` only to use `POST /chat`. Registration, sign-in, conversation management, tasks, and notes work with SQLite alone. The environment template lists the model and server settings. [.env.example](.env.example)

### Docker Compose

```bash
docker compose up --build -d
curl -fsS http://127.0.0.1:8000/ready
```

The API binds to loopback port 8000. The SQLite volume survives container recreation. Reuse the signing key on restarts to keep unexpired sessions valid. [Data handling and upgrades](docs/data-handling.md)

### Python

Install Python 3.11 or later and uv, then run the API from the repository root.

```bash
uv sync --locked
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

## Try the API

Swagger UI is available at `http://127.0.0.1:8000/docs` and loads browser assets from jsDelivr. Use the checked-in schema for offline reference. `GET /health` checks whether the process responds. `GET /ready` checks SQLite readiness. [OpenAPI schema](openapi.json)

![Local Swagger UI showing health checks, authentication, and protected chat routes](docs/images/local-api.png)

The example below registers a disposable account, extracts its token, and creates a task. Choose a fresh synthetic email for another run.

```bash
BASE_URL=http://127.0.0.1:8000
DEMO_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')

TOKEN=$(
  printf '{"email":"portfolio-demo@example.com","full_name":"Demo User","password":"%s"}' "$DEMO_PASSWORD" |
    curl -fsS "$BASE_URL/auth/register" -H 'Content-Type: application/json' --data-binary @- |
    python3 -c 'import json,sys; print(json.load(sys.stdin)["token"]["access_token"])'
)

curl -fsS "$BASE_URL/tasks" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Review the API design","description":"Prepare a synthetic demo"}'

curl -fsS "$BASE_URL/tasks" -H "Authorization: Bearer $TOKEN"
```

With a model key configured, send a message to the assistant. Keep the returned `conversation_id` to continue the same conversation.

```bash
curl -fsS "$BASE_URL/chat" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"message":"Save a note to bring a notebook to the design review."}'
```

| Operation | Route |
| --- | --- |
| Register or sign in | `POST /auth/register`, `POST /auth/login` |
| Send a chat message | `POST /chat` |
| Create or list conversations | `POST /chat/conversations`, `GET /chat/conversations` |
| Read conversation history | `GET /chat/conversations/{conversation_id}` |
| Create, list, or update tasks | `POST /tasks`, `GET /tasks`, `PATCH /tasks/{task_id}/status` |
| Save or search notes | `POST /notes`, `GET /notes/search?q=keyword` |
| Check process or database health | `GET /health`, `GET /ready` |

Chat, conversation, task, and note routes require a bearer token. Use a task status of `pending`, `in_progress`, or `completed`.

## Tests

```bash
uv run pytest
```

Tests use disposable SQLite databases and substitute model responses. They exercise the application contract independently of a live provider account.

## Limitations and roadmap

- SQLite supports a single local deployment. Evaluate a managed database and migrations before running multiple replicas.
- Chat sends conversation context and tool results to the configured provider. Use synthetic data for demos. [Data handling](docs/data-handling.md)
- Model-generated write actions can persist before a final reply arrives. Cached idempotency keys and an action log are candidates for a future version.
- Model quality, provider latency, and tool-selection reliability vary by model and configuration.

[Contribution guide](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [License](LICENSE)
