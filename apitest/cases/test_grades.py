from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

from openpyxl import Workbook

from apitest.guided_assistant_support import PREFIX, csrf, identity, write
from campusclaw import db

GRADES = "/grades"
HEADER = "学号,姓名,科目,成绩\n"
VALID = "00123,测试同学,数学,120\n00123,测试同学,物理,80\n"


def get(client, token, path):
    return client.get(PREFIX + GRADES + path, headers=token)


def bind(client, token, account, number="00123", name="测试同学"):
    return write(
        client,
        token,
        f"{GRADES}/students/{account}/binding",
        {
            "student_number": number,
            "name": name,
        },
    )


def upload(client, token, content, title="期中", filename="grades.csv", year="2026", semester="2"):
    return client.post(
        PREFIX + GRADES + "/exams",
        headers=csrf(client, token),
        data={
            "title": title,
            "year": year,
            "semester": semester,
            "file": (BytesIO(content), filename),
        },
        content_type="multipart/form-data",
    )


def student_id(client, token):
    response = get(client, token, "/students")
    return response.get_json()["data"]["items"][0]["id"]


def test_grade_binding_is_scoped_and_preserves_leading_zero(app):
    a, at = identity(app, "teacher-a")
    b, bt = identity(app, "teacher-b")
    student, st = identity(app, "student-a")
    aid, bid = student_id(a, at), student_id(b, bt)
    assert bind(a, at, bid).data == bind(a, at, 999).data
    assert bind(a, at, bid).status_code == 404
    assert bind(student, st, aid).status_code == 403
    assert bind(a, at, aid).status_code == 201
    assert bind(a, at, aid, "00345").status_code == 409
    assert get(a, at, "/students").get_json()["data"]["items"][0]["student_number"] == "00123"
    assert bind(b, bt, bid).status_code == 201


def test_csv_xlsx_and_grade_history_statistics(app):
    a, at = identity(app, "teacher-a")
    student, st = identity(app, "student-a")
    other, ot = identity(app, "student-b")
    b, bt = identity(app, "teacher-b")
    aid = student_id(a, at)
    assert bind(a, at, aid).status_code == 201
    assert bind(b, bt, student_id(b, bt)).status_code == 201
    assert upload(a, at, (HEADER + VALID).encode()).status_code == 201
    book = Workbook()
    for row in (
        ("学号", "姓名", "科目", "成绩"),
        ("00123", "测试同学", "数学", 120),
        ("00123", "测试同学", "物理", 80),
    ):
        book.active.append(row)
    stream = BytesIO()
    book.save(stream)
    result = upload(b, bt, stream.getvalue(), filename="grades.xlsx")
    assert result.status_code == 201 and result.get_json()["data"]["count"] == 2
    assert (
        upload(a, at, (HEADER + VALID.replace("120", "0")).encode(), title="期末").status_code
        == 201
    )
    assert upload(a, at, (HEADER + VALID).encode(), title="往期", year="2025").status_code == 201
    personal = get(student, st, "/history?limit=2").get_json()["data"]
    assert personal["has_more"] and len(personal["items"]) == 2
    assert {row["year"] for row in get(student, st, "/history").get_json()["data"]["items"]} == {
        2025,
        2026,
    }
    assert get(student, st, f"/history?student_id={aid}").status_code == 403
    assert (
        get(b, bt, f"/history?student_id={aid}").data == get(b, bt, "/history?student_id=999").data
    )
    assert get(b, bt, f"/history?student_id={aid}").status_code == 404
    for client, token in ((student, st), (a, at), (other, ot)):
        result = get(client, token, "/analysis?year=2026&semester=2").get_json()["data"]["items"]
        assert result[0]["percent"] == 80 and result[0]["count"] == 1
        assert {item["maximum"] for item in result} == {100, 150}
    math = get(a, at, "/analysis?year=2026&semester=2&subject=数学").get_json()["data"]["items"]
    assert [row["score"] for row in math] == [120, 0]
    assert get(a, at, "/analysis?year=2026&semester=3").status_code == 400


def test_invalid_upload_is_atomic_and_same_title_race_writes_once(app):
    a, at = identity(app, "teacher-a")
    assert bind(a, at, student_id(a, at)).status_code == 201
    for content in (
        VALID + "00999,错误同学,化学,90\n",
        VALID + "00123,测试同学,数学,125\n",
        VALID.replace(",80", ",101"),
        VALID.replace(",80", ",NaN"),
    ):
        result = upload(a, at, (HEADER + content).encode())
        assert result.status_code == 400
        assert result.get_json()["data"]["errors"][0]["line"] >= 2
    assert upload(a, at, b"not a workbook", filename="test.xls").status_code == 415
    assert upload(a, at, b"x" * (5 * 1024 * 1024 + 1)).status_code == 413
    assert upload(a, at, (HEADER + VALID * 2501).encode()).status_code == 400
    assert get(a, at, "/terms").get_json()["data"]["items"] == []

    def concurrent(_):
        client, token = identity(app, "teacher-a")
        return upload(client, token, (HEADER + VALID).encode()).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(concurrent, range(2))) == [201, 409]
    with app.app_context():
        conn = db.get_db()
        assert conn.execute("SELECT COUNT(*) FROM grade_exams").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM grade_results").fetchone()[0] == 2
        log = conn.execute(
            "SELECT payload FROM operation_logs WHERE payload LIKE ?", ("%grades.import rows=2%",)
        ).fetchone()[0]
        assert "测试同学" not in log and "00123" not in log


def test_class_average_counts_only_submitted_scores(app):
    with app.app_context(), db.get_db() as connection:
        second = connection.execute(
            "INSERT INTO users(username,password_hash,role,class_id,created_at) "
            "SELECT ?,password_hash,role,class_id,created_at FROM users WHERE username=?",
            ("student-a-extra", "student-a"),
        ).lastrowid
    teacher, token = identity(app, "teacher-a")
    first = student_id(teacher, token)
    assert bind(teacher, token, first).status_code == 201
    assert bind(teacher, token, second, "00124", "另一同学").status_code == 201
    content = HEADER + VALID + "00124,另一同学,数学,0\n"
    assert upload(teacher, token, content.encode()).status_code == 201
    suffix = "?year=2026&semester=2"
    rows = get(teacher, token, "/analysis" + suffix).get_json()["data"]["items"]
    subjects = {item["subject"]: item for item in rows}
    assert (subjects["数学"]["score"], subjects["数学"]["count"]) == (60, 2)
    assert (subjects["物理"]["score"], subjects["物理"]["count"]) == (80, 1)
    personal = get(teacher, token, f"/history?student_id={second}").get_json()["data"]["items"]
    assert len(personal) == 1 and personal[0]["score"] == 0
    assert personal[0]["student_number"] == "00124"
