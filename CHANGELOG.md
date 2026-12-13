# Changelog

## v0.1.0 · 2026-12-13

- Package the FastAPI app with reproducible Python and Docker Compose setups and persistent SQLite.
- Require JWT authentication and scope tasks, notes, and conversations to their owners.
- Preserve pre-upgrade rows while adding nullable ownership fields.
- Wire the OpenAI Responses API to validated task and note actions.
- Add source scanning, automated checks, and a container smoke workflow.
