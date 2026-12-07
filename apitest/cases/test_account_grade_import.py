from io import BytesIO
from uuid import uuid4

from openpyxl import Workbook

from apitest.cases.test_class_grade_batch import add_students
from apitest.guided_assistant_support import PREFIX, csrf, identity

RAW = "账号,数学,英语\nstudent-a,120,130\n".encode()


def upload(client, headers, raw=RAW, *, rid=None, title="账号考试", filename="account.csv"):
    return client.post(
        PREFIX + "/grades/accounts/exams",
        headers=csrf(client, headers),
        data={
            "title": title,
            "year": "2026",
            "semester": "2",
            "request_id": rid or str(uuid4()),
            "file": (BytesIO(raw), filename),
        },
        content_type="multipart/form-data",
    )


def test_account_import_without_binding_persists_and_is_idempotent(app):
    add_students(app, 1)
    teacher, headers = identity(app, "teacher-a")
    raw = "账号,数学,英语\nstudent-a,120,130\nstudent-a-000,0,\n".encode()
    rid = str(uuid4())
    first = upload(teacher, headers, raw, rid=rid)
    assert first.status_code == 201
    assert first.get_json()["data"]["student_count"] == 2
    assert first.get_json()["data"]["count"] == 3
    assert first.get_json()["data"]["missing_count"] == 1
    again = upload(teacher, headers, raw, rid=rid)
    assert again.status_code == 200 and again.get_json() == first.get_json()
    assert upload(teacher, headers, raw.replace(b"120", b"121"), rid=rid).status_code == 409
    assert upload(teacher, headers, raw).status_code == 409
    student, token = identity(app, "student-a")
    path = PREFIX + "/grades/history?year=2026&semester=2"
    own = student.get(path, headers=token).get_json()["data"]["items"]
    assert len(own) == 2 and {row["score"] for row in own} == {120, 130}
    other, token = identity(app, "student-a-000")
    assert other.get(path, headers=token).get_json()["data"]["items"][0]["score"] == 0
    foreign, token = identity(app, "student-b")
    assert foreign.get(path, headers=token).get_json()["data"]["items"] == []


def test_account_import_errors_are_atomic_and_scoped(app):
    teacher, token = identity(app, "teacher-a")
    for account in ("student-b", "missing", "teacher-a"):
        bad = f"账号,数学\nstudent-a,120\n{account},100\n".encode()
        response = upload(teacher, token, bad)
        assert response.status_code == 400
        assert response.get_json()["data"]["errors"][0]["line"] == 3
        assert response.get_json()["data"]["errors"][0]["message"] == "账号不存在或不属于本班学生"
    for raw in (
        "账号,数学\nstudent-a,151\n",
        "账号,数学\nstudent-a,100\nstudent-a,90\n",
        "姓名,数学\nstudent-a,100\n",
        "账号,数学\nstudent-a,\n",
    ):
        assert upload(teacher, token, raw.encode()).status_code == 400
    assert teacher.get(PREFIX + "/grades/terms", headers=token).get_json()["data"]["items"] == []
    roster = teacher.get(PREFIX + "/grades/students", headers=token).get_json()["data"]["items"]
    assert all(row["student_number"] is None for row in roster)
    student, student_token = identity(app, "student-a")
    assert upload(student, student_token).status_code == 403
    assert app.test_client().post(PREFIX + "/grades/accounts/exams").status_code == 401


def test_account_xlsx_template_and_import(app):
    teacher, token = identity(app, "teacher-a")
    for kind in ("csv", "xlsx"):
        response = teacher.get(PREFIX + f"/grades/accounts/template/{kind}", headers=token)
        assert response.status_code == 200
    book = Workbook()
    book.active.append(["学生账号", "数学", "物理"])
    book.active.append(["student-a", 125, 85])
    output = BytesIO()
    book.save(output)
    response = upload(teacher, token, output.getvalue(), filename="grades.xlsx")
    assert response.status_code == 201 and response.get_json()["data"]["count"] == 2


def test_account_import_concurrent_retry_has_one_exam(app):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from campusclaw import db

    identities = [identity(app, "teacher-a") for _ in range(2)]
    ready = Barrier(2)
    rid = str(uuid4())

    def submit(pair):
        client, headers = pair
        ready.wait(timeout=10)
        return upload(client, headers, rid=rid).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, identities)) == [200, 201]
    with app.app_context():
        connection = db.get_db()
        assert connection.execute("SELECT count(*) FROM grade_exams").fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM grade_results").fetchone()[0] == 2
        assert connection.execute("SELECT count(*) FROM grade_import_batches").fetchone()[0] == 1


def test_account_import_audit_failure_rolls_back_everything(app, monkeypatch):
    from campusclaw import db

    teacher, headers = identity(app, "teacher-a")
    original = db.record_operation

    def fail_grade_audit(*args, **kwargs):
        if str(args[2] if len(args) > 2 else kwargs.get("operation", "")).startswith("grades."):
            raise RuntimeError("injected grade audit failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(db, "record_operation", fail_grade_audit)
    response = upload(teacher, headers)
    assert response.status_code == 503
    with app.app_context():
        connection = db.get_db()
        for table in (
            "grade_exams",
            "grade_results",
            "grade_import_batches",
            "student_grade_profiles",
        ):
            assert connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
