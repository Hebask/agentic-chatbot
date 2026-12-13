# Contributing

Open an issue with the smallest reproducible example. Use synthetic accounts, tasks, notes, and conversation messages in code and reports. Share sanitized logs and the specific route, status, and behavior you observed.

Create a branch from `main`, make a focused change, and run the checks before opening a pull request.

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy src/app
uv run pytest
```

Explain the reason for the change and the verification in the pull request. For database or tool changes, describe how the change affects ownership, legacy rows, and retries. Use Conventional Commit subjects such as `fix: scope note searches to the account`. Keep changes to `main` in reviewed pull requests.
