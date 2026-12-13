def test_create_and_list_tasks(client, auth_headers) -> None:
    create_response = client.post(
        "/tasks",
        headers=auth_headers,
        json={
            "title": "Write report",
            "description": "Prepare final submission report",
        },
    )
    assert create_response.status_code == 200

    list_response = client.get("/tasks", headers=auth_headers)
    assert list_response.status_code == 200
    data = list_response.json()
    assert isinstance(data, list)
    assert [task["title"] for task in data] == ["Write report"]


def test_update_task_status(client, auth_headers) -> None:
    create_response = client.post(
        "/tasks",
        headers=auth_headers,
        json={
            "title": "Prepare slides",
            "description": "Create project presentation",
        },
    )
    task_id = create_response.json()["id"]

    update_response = client.patch(
        f"/tasks/{task_id}/status",
        headers=auth_headers,
        json={"status": "completed"},
    )
    assert update_response.status_code == 200
    data = update_response.json()
    assert data["status"] == "completed"
