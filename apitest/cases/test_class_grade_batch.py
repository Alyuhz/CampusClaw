import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest
from openpyxl import load_workbook

from apitest.cases.test_grades import HEADER, VALID, bind, get, student_id, upload
from apitest.guided_assistant_support import PREFIX, csrf, identity
from campusclaw import db, grades

BATCH = PREFIX + "/grades/batch/"
WIDE = "学号,姓名,数学,物理\n00123,样例一,0,80\n00124,样例二,135,\n".encode()


def post(client, token, action, raw=WIDE, filename="class.csv", **fields):
    if action == "preview":
        fields = {"title": "整班期中", "year": "2026", "semester": "2", **fields}
    return client.post(
        BATCH + action,
        headers=csrf(client, token),
        data={**fields, "file": (BytesIO(raw), filename)},
        content_type="multipart/form-data",
    )


def confirm(client, token, preview, bindings, raw=WIDE, filename="class.csv"):
    return post(
        client,
        token,
        "confirm",
        raw,
        filename,
        preview_token=preview,
        bindings=json.dumps(bindings),
    )


def data(response):
    return response.get_json()["data"]


def add_students(app, count):
    with app.app_context(), db.get_db() as connection:
        connection.executemany(
            "INSERT INTO users(username,password_hash,role,class_id,created_at) "
            "SELECT ?,password_hash,role,class_id,created_at FROM users WHERE username='student-a'",
            ((f"student-a-{i:03}",) for i in range(count)),
        )


@pytest.mark.parametrize("format_name", ["csv", "xlsx"])
def test_40_student_preview_then_commit(app, format_name):
    add_students(app, 39)
    teacher, token = identity(app, "teacher-a")
    template = teacher.get(BATCH + "template/" + format_name, headers=token)
    assert template.status_code == 200
    rows = [["学号", "姓名", "数学", "物理"]] + [
        [f"{i:05}", f"样例{i}", 0 if i == 0 else 120, None if i == 0 else 80] for i in range(40)
    ]
    if format_name == "csv":
        raw = "\n".join(",".join(str(v) if v is not None else "" for v in row) for row in rows)
        raw = raw.encode()
    else:
        book = load_workbook(BytesIO(template.data))
        sheet = book.active
        sheet.delete_rows(1)
        for row in rows:
            sheet.append(row)
        stream = BytesIO()
        book.save(stream)
        raw = stream.getvalue()
    name = f"class.{format_name}"
    preview = post(teacher, token, "preview", raw, name)
    assert preview.status_code == 200
    result = data(preview)
    assert (result["student_count"], result["count"], result["missing_count"]) == (40, 79, 1)
    assert result["students"][0]["student_number"] == "00000"
    assert len(result["available"]) == 40
    assert data(get(teacher, token, "/terms"))["items"] == []
    assert all(
        not item["student_number"] for item in data(get(teacher, token, "/students"))["items"]
    )
    bindings = {
        student["student_number"]: account["id"]
        for student, account in zip(result["students"], result["available"], strict=True)
    }
    created = confirm(teacher, token, result["preview_token"], bindings, raw, name)
    replay = confirm(teacher, token, result["preview_token"], bindings, raw, name)
    assert created.status_code == 201 and replay.status_code == 200
    assert data(created) == data(replay)
    student, st = identity(app, "student-a")
    history = data(get(student, st, "/history"))["items"]
    assert [(row["student_number"], row["subject"], row["score"]) for row in history] == [
        ("00000", "数学", 0)
    ]
    with app.app_context():
        conn = db.get_db()
        assert conn.execute("SELECT count(*) FROM grade_exams").fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM grade_results").fetchone()[0] == 79
        logs = conn.execute("SELECT payload FROM operation_logs").fetchall()
        assert not any("样例0" in row[0] or "00000" in row[0] for row in logs)


def test_preview_integrity_permissions_and_binding_races(app, monkeypatch):
    add_students(app, 1)
    a, at = identity(app, "teacher-a")
    b, bt = identity(app, "teacher-b")
    student, st = identity(app, "student-a")
    assert post(student, st, "preview").status_code == 403
    result = data(post(a, at, "preview"))
    token = result["preview_token"]
    first, second = [item["id"] for item in result["available"]]
    assignments = {"00123": first, "00124": second}
    assert confirm(b, bt, token, assignments).status_code == 404
    assert confirm(a, at, token, {"00123": first, "00124": first}).status_code == 400
    outside = confirm(a, at, token, {"00123": first, "00124": student_id(b, bt)})
    absent = confirm(a, at, token, {"00123": first, "00124": 999})
    assert outside.status_code == absent.status_code == 404 and outside.data == absent.data
    assert confirm(a, at, token, assignments, WIDE + b"\n").status_code == 409
    assert confirm(a, at, token + "!", assignments).status_code == 409
    real = grades.batch_signer

    class Expired:
        def loads(self, signed, max_age):
            assert max_age == 900
            return real().loads(signed, max_age=-1)

    with monkeypatch.context() as patch:
        patch.setattr(grades, "batch_signer", Expired)
        assert confirm(a, at, token, assignments).status_code == 409
    assert bind(a, at, second, "00777", "并发绑定").status_code == 201
    assert confirm(a, at, token, assignments).status_code == 409
    assert data(get(a, at, "/terms"))["items"] == []
    assert sum(p["student_number"] is not None for p in data(get(a, at, "/students"))["items"]) == 1


def test_row_errors_names_old_format_and_concurrent_confirmation(app):
    add_students(app, 1)
    teacher, token = identity(app, "teacher-a")
    for raw in (
        "学号,姓名,数学,数\n00123,样例一,80,90\n".encode(),
        WIDE + "00123,样例一,140,80\n".encode(),
        WIDE.replace(b",80", b",101"),
        WIDE.replace(b"135,", b","),
    ):
        response = post(teacher, token, "preview", raw)
        assert response.status_code == 400
        assert data(response)["errors"][0]["line"] in (1, 2, 3, 4)
    first = student_id(teacher, token)
    assert bind(teacher, token, first, name="测试同学").status_code == 201
    mismatch = post(teacher, token, "preview")
    assert mismatch.status_code == 400 and data(mismatch)["errors"][0]["field"] == "姓名"
    assert upload(teacher, token, (HEADER + VALID).encode(), title="旧长表").status_code == 201
    raw = WIDE.decode().replace("样例一", "测试同学").encode()
    previews = [data(post(teacher, token, "preview", raw)) for _ in range(2)]
    assert previews[0]["students"][0]["student_id"] == first
    second = previews[0]["available"][0]["id"]

    def submit(preview):
        local, headers = identity(app, "teacher-a")
        return confirm(local, headers, preview["preview_token"], {"00124": second}, raw).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, previews)) == [201, 409]


def test_existing_exam_rolls_back_new_bindings(app):
    add_students(app, 1)
    teacher, token = identity(app, "teacher-a")
    first = student_id(teacher, token)
    assert bind(teacher, token, first, name="样例一").status_code == 201
    raw = (HEADER + "00123,样例一,数学,110\n").encode()
    assert upload(teacher, token, raw, title="整班期中").status_code == 201
    result = data(post(teacher, token, "preview"))
    second = result["available"][0]["id"]
    assert confirm(teacher, token, result["preview_token"], {"00124": second}).status_code == 409
    profiles = data(get(teacher, token, "/students"))["items"]
    assert next(p for p in profiles if p["id"] == second)["student_number"] is None
    history = data(get(teacher, token, f"/history?student_id={first}"))["items"]
    assert len(history) == 1 and history[0]["score"] == 110
