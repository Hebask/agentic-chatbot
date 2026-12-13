# Architecture and design decisions

Agentic Task and Knowledge Chatbot is a FastAPI service with conversational access to personal tasks and notes. A direct HTTP client can perform the same supported operations. Both paths use domain services and owner-scoped SQLAlchemy repositories.

## Source layout

| Directory | Responsibility |
| --- | --- |
| `src/app/api/` | HTTP validation, JWT authentication, route handlers |
| `src/app/schemas/` | Pydantic request, response, and validation models |
| `src/app/services/` | Authentication, task and note behavior, conversation and provider orchestration |
| `src/app/tools/` | Function definitions, argument validation, application dispatch |
| `src/app/repositories/` | Owner-scoped queries and writes |
| `src/app/db/` | SQLite sessions, schema initialization, account and domain records |
| `src/app/core/` | Runtime settings and application errors |

## Request and tool flow

```mermaid
sequenceDiagram
    participant C as Client
    participant A as FastAPI
    participant D as SQLite
    participant P as OpenAI Responses API

    C->>A: POST /chat with bearer token
    A->>D: Resolve account and owned conversation
    A->>P: Send recent context and available functions
    opt Model requests a function
        P-->>A: Call ID, function name, and JSON arguments
        A->>A: Validate function and arguments
        A->>D: Execute against authenticated account
        A->>P: Return result with matching call ID
    end
    P-->>A: Final assistant reply
    A->>D: Save conversation messages
    A-->>C: Reply and conversation ID
```

The application advertises five server-defined functions. It validates each requested function and its arguments, then supplies the current account from the authenticated request. Records remain scoped to that account even if a model produces an ID belonging to another user.

| Function | Effect |
| --- | --- |
| `create_task` | Create a task |
| `list_tasks` | Read current tasks |
| `update_task_status` | Update the status of an owned task |
| `save_note` | Save a note with optional tags and importance |
| `search_notes` | Search notes by keyword |

The provider request includes up to 15 prior messages, the current message, and function definitions. The agent executes at most five tool rounds per request. Follow-up requests resubmit the response items and supply the tool result with the model's call ID. Keeping this association explicit lets a wire-level test verify the request body and continuation even when a live model account is unavailable.

## Authentication and ownership

Registration creates a user and issues a short-lived JWT. Sign-in verifies the password and issues the same token shape. The server checks the signature and expiration and loads the active account for protected requests. The validated account ID scopes conversations, tasks, and notes. Messages inherit ownership through their conversation.

Repository filters enforce this rule for both the HTTP API and the agent. That shared boundary matters because model-generated tool requests reach the same data paths as direct client requests.

## Persistence and failure behavior

SQLite provides durable storage for a single API instance. The application initializes its schema at startup and preserves pre-upgrade rows. Unassigned legacy rows are hidden from account queries until an administrator establishes ownership outside the public API. [Data handling and upgrades](data-handling.md)

The model and SQLite have separate failure boundaries. A local task or note write can commit before a later model request fails. Check the current records after a failed chat turn before submitting the same action again. A future retry protocol could add request-level idempotency keys and an action log.

## Verification

- Application tests exercise auth, ownership, direct operations, and conversations against a scratch SQLite database.
- Scripted model responses exercise the action loop deterministically. An SDK transport check exercises the actual Responses API request shape.
- The container smoke test checks API startup, readiness, and SQLite-backed routes using synthetic data.

The service is designed for loopback use. Remote deployment requires HTTPS, tighter abuse controls, and an explicit data retention policy. [Data handling](data-handling.md)
