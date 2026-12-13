def test_create_and_search_note(client, auth_headers) -> None:
    create_response = client.post(
        "/notes",
        headers=auth_headers,
        json={
            "title": "Meeting Notes",
            "content": "Discussed FastAPI architecture and agent workflow",
        },
    )
    assert create_response.status_code == 200

    search_response = client.get("/notes/search?q=FastAPI", headers=auth_headers)
    assert search_response.status_code == 200
    data = search_response.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert "FastAPI" in data[0]["content"]


def test_note_search_excludes_other_accounts(client, auth_headers, register) -> None:
    token = register(email="second@example.com")["token"]["access_token"]
    other_headers = {"Authorization": f"Bearer {token}"}
    response = client.post(
        "/notes",
        headers=auth_headers,
        json={"content": "Synthetic private note about FastAPI"},
    )
    assert response.status_code == 200

    response = client.get("/notes/search", headers=other_headers, params={"q": "FastAPI"})
    assert response.status_code == 200
    assert response.json() == []
