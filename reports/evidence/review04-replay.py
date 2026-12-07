"""Review-04 独立重放：SEC-03-A 学生上传 403 三表无变化；SEC-02-A 跨班与不存在同体 404。"""

import json
import pathlib
import sqlite3
import sys

import requests

BASE = "http://127.0.0.1:5000"
ROOT = pathlib.Path(sys.argv[1])
KEYWORD = "聚变等离子体磁约束"


def env(name):
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(name + "="):
            return line.split("=", 1)[1]
    raise KeyError(name)


def counts():
    db = sqlite3.connect(ROOT / env("DATABASE_PATH"))
    try:
        return [
            db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("materials", "chunks", "chunks_fts")
        ]
    finally:
        db.close()


def login(username, password):
    s = requests.Session()
    r = s.post(
        f"{BASE}/api/v1/auth/login", json={"username": username, "password": password}, timeout=10
    )
    r.raise_for_status()
    token = r.json()["data"]["token"]
    s.headers["Authorization"] = f"Bearer {token}"
    return s


def csrf(s):
    r = s.get(f"{BASE}/api/v1/auth/csrf", timeout=10)
    r.raise_for_status()
    return r.json()["data"]["csrf_token"]


def upload(s, name, text):
    return s.post(
        f"{BASE}/api/v1/materials",
        files={"file": (name, text.encode("utf-8"), "text/markdown")},
        data={"title": "review04 重放资料"},
        headers={"X-CSRF-Token": csrf(s)},
        timeout=15,
    )


out = {"baseline_commit": sys.argv[2], "checks": []}


def check(name, ok, detail):
    out["checks"].append({"name": name, "pass": bool(ok), "detail": detail})


before = counts()
check("SEC-03-A 前置三表为0", before == [0, 0, 0], {"counts_before": before})

student = login("student-a", env("SEED_STUDENT_PASSWORD"))
r = upload(student, "student.txt", f"学生尝试上传 {KEYWORD}")
after = counts()
check("SEC-03-A 学生上传403", r.status_code == 403, {"status": r.status_code, "body": r.json()})
check("SEC-03-A 拒绝后三表不变", after == before, {"counts_after": after})

teacher = login("teacher-a", env("SEED_TEACHER_PASSWORD"))
r = upload(teacher, "lecture.md", f"# 讲义\n{KEYWORD} 是本课程第十周内容。\n")
check("SEC-03-A 教师上传201", r.status_code == 201, {"status": r.status_code, "body": r.json()})
material_id = r.json()["data"]["id"]

sa = login("student-a", env("SEED_STUDENT_PASSWORD"))
sb = login("student-b", env("SEED_STUDENT_PASSWORD"))
ra = sa.get(f"{BASE}/api/v1/search", params={"q": KEYWORD}, timeout=10)
rb = sb.get(f"{BASE}/api/v1/search", params={"q": KEYWORD}, timeout=10)
check(
    "SEC-02-A 本班检索命中",
    ra.status_code == 200 and len(ra.json()["data"]["items"]) >= 1,
    {"status": ra.status_code, "hits": len(ra.json()["data"]["items"])},
)
check(
    "SEC-02-A 跨班检索为空",
    rb.status_code == 200 and rb.json()["data"]["items"] == [],
    {"status": rb.status_code, "items": rb.json()["data"]["items"]},
)

rb_forge = sb.get(f"{BASE}/api/v1/search", params={"q": KEYWORD, "class_id": "class-a"}, timeout=10)
check(
    "SEC-02-A 伪造class_id不扩权",
    rb_forge.status_code == 200 and rb_forge.json()["data"]["items"] == [],
    {"status": rb_forge.status_code},
)

r_cross = sb.get(f"{BASE}/api/v1/materials/{material_id}", timeout=10)
r_missing = sb.get(f"{BASE}/api/v1/materials/999999", timeout=10)
check("SEC-02-A 跨班详情404", r_cross.status_code == 404, {"status": r_cross.status_code})
check("SEC-02-A 不存在详情404", r_missing.status_code == 404, {"status": r_missing.status_code})
check(
    "SEC-02-A 两响应体逐字节一致",
    r_cross.content == r_missing.content,
    {"cross_body": r_cross.text, "missing_body": r_missing.text},
)

out["all_pass"] = all(c["pass"] for c in out["checks"])
print(json.dumps(out, ensure_ascii=False, indent=2))
sys.exit(0 if out["all_pass"] else 1)
