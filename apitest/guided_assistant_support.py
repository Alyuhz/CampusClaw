import json
from pathlib import Path
from uuid import uuid4

from tests.test_api import upload_material

PREFIX = "/api/v1"
QUESTION = "方程的已知条件是什么？"
MATERIAL = "方程方法：列出已知条件和未知量，保持等式两边相等。"


def csrf(client, headers):
    token = client.get(PREFIX + "/auth/csrf", headers=headers).get_json()["data"]["csrf_token"]
    return {**headers, "X-CSRF-Token": token}


def write(client, headers, path, data, method="POST", **options):
    return client.open(
        PREFIX + path, method=method, headers=csrf(client, headers), json=data, **options
    )


def identity(app, username):
    client = app.test_client()
    password = "teacher-pass" if username.startswith("teacher") else "student-pass"
    result = client.post(PREFIX + "/auth/login", json={"username": username, "password": password})
    assert result.status_code == 200
    return client, {"Authorization": "Bearer " + result.get_json()["data"]["token"]}


def setup(app, *, evidence=True):
    if evidence:
        teacher, token = identity(app, "teacher-a")
        assert upload_material(teacher, token, "一元方程方法", MATERIAL).status_code == 201
    student, token = identity(app, "student-a")
    skill_id = student.get(PREFIX + "/skills", headers=token).get_json()["data"]["items"][0]["id"]
    created = write(student, token, "/conversations", {"skill_id": skill_id})
    assert created.status_code == 201
    return student, token, created.get_json()["data"]["id"]


def send(client, headers, conversation_id, question=QUESTION, message_id=None, **options):
    return write(
        client,
        headers,
        f"/conversations/{conversation_id}/messages",
        {"content": question, "client_message_id": message_id or str(uuid4())},
        **options,
    )


def frames(raw):
    results = []
    for frame in raw.decode().strip().split("\n\n"):
        if frame.startswith(":"):
            continue
        sequence, event, value = frame.splitlines()
        assert int(sequence.removeprefix("id: ")) == len(results) + 1
        results.append((event.removeprefix("event: "), json.loads(value.removeprefix("data: "))))
    return results


def run_file(file):
    import sys

    from apitest.run_all import ROOT, main

    raise SystemExit(main([str(Path(file).resolve().relative_to(ROOT)), *sys.argv[1:]]))
