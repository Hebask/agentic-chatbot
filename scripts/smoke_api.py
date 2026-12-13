"""Exercise a disposable Compose API without contacting a model provider."""

import argparse
import json
import secrets
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def request(
    base: str,
    path: str,
    *,
    method: str = "GET",
    token: str | None = None,
    payload: dict[str, Any] | None = None,
    expect: int = 200,
) -> Any:
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(f"{base}{path}", data=data, method=method, headers=headers)
    try:
        with urlopen(req, timeout=10) as response:
            assert response.status == expect
            return json.load(response)
    except HTTPError as error:
        if error.code != expect:
            raise AssertionError(f"{method} {path} returned HTTP {error.code}") from None
        return None


def register(base: str, label: str) -> str:
    result = request(
        base,
        "/auth/register",
        method="POST",
        payload={
            "email": f"synthetic-{label}@example.com",
            "full_name": f"Synthetic {label}",
            "password": secrets.token_urlsafe(24),
        },
    )
    return str(result["token"]["access_token"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("state", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()

    assert request(args.base, "/health") == {"status": "ok"}
    assert request(args.base, "/ready") == {"status": "ready"}
    assert request(args.base, "/openapi.json")["openapi"].startswith("3.")
    request(args.base, "/tasks", expect=401)
    if args.verify:
        state = json.loads(args.state.read_text(encoding="utf-8"))
        tasks = request(args.base, "/tasks", token=state["owner"])
        assert [task["id"] for task in tasks] == [state["id"]]
        assert request(args.base, "/tasks", token=state["other"]) == []
        print("The authenticated task survived container replacement and stayed private.")
        return

    owner = register(args.base, "owner")
    other = register(args.base, "other")
    task = request(
        args.base, "/tasks", method="POST", token=owner, payload={"title": "Synthetic smoke task"}
    )
    assert task["title"] == "Synthetic smoke task"
    assert request(args.base, "/tasks", token=other) == []
    request(
        args.base,
        f"/tasks/{task['id']}/status",
        method="PATCH",
        token=other,
        payload={"status": "completed"},
        expect=404,
    )
    args.state.write_text(
        json.dumps({"owner": owner, "other": other, "id": task["id"]}), encoding="utf-8"
    )
    print("The Compose API checked readiness, authentication, and account isolation.")


if __name__ == "__main__":
    main()
