"""Review-07 交叉重放：登录、教师上传201、学生问答200、换班404（同步四步）。"""
import json
import pathlib
import sys

import requests

BASE = "http://127.0.0.1:5000"
ROOT = pathlib.Path(sys.argv[1])
KEYWORD = "数据库事务隔离级别"


def env(name):
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(name + "="):
            return line.split("=", 1)[1]
    raise KeyError(name)


def login(username, password):
    s = requests.Session()
    r = s.post(f"{BASE}/api/v1/auth/login",
               json={"username": username, "password": password}, timeout=10)
    r.raise_for_status()
    s.headers["Authorization"] = f"Bearer {r.json()['data']['token']}"
    return s, r


def csrf(s):
    return s.get(f"{BASE}/api/v1/auth/csrf", timeout=10).json()["data"]["csrf_token"]


out = {"baseline_commit": sys.argv[2], "checks": []}


def check(name, ok, detail):
    out["checks"].append({"name": name, "pass": bool(ok), "detail": detail})


teacher, rt = login("teacher-a", env("SEED_TEACHER_PASSWORD"))
check("登录教师200", rt.status_code == 200, {"role": rt.json()["data"]["user"]["role"]})

lecture = f"# 数据库\n{KEYWORD}分为读未提交、读已提交、可重复读、串行化。\n"
r = teacher.post(f"{BASE}/api/v1/materials",
                 files={"file": ("db.md", lecture.encode(), "text/markdown")},
                 data={"title": "review07 讲义"},
                 headers={"X-CSRF-Token": csrf(teacher)}, timeout=15)
check("教师上传201", r.status_code == 201, {"status": r.status_code})
material_id = r.json()["data"]["id"]

student, rs = login("student-a", env("SEED_STUDENT_PASSWORD"))
check("登录学生200", rs.status_code == 200, {"role": rs.json()["data"]["user"]["role"]})
r = student.post(f"{BASE}/api/v1/ask",
                 json={"question": f"{KEYWORD}有哪些？"},
                 headers={"X-CSRF-Token": csrf(student)}, timeout=30)
body = r.json()
check("学生问答200且带引用", r.status_code == 200 and len(body["data"].get("citations", [])) >= 1,
      {"status": r.status_code, "citations": body["data"].get("citations", [])})

other, _ = login("student-b", env("SEED_STUDENT_PASSWORD"))
r_cross = other.get(f"{BASE}/api/v1/materials/{material_id}", timeout=10)
r_missing = other.get(f"{BASE}/api/v1/materials/999999", timeout=10)
check("换班详情404且同体", r_cross.status_code == 404 and r_cross.content == r_missing.content,
      {"status": r_cross.status_code, "body": r_cross.text})

out["all_pass"] = all(c["pass"] for c in out["checks"])
print(json.dumps(out, ensure_ascii=False, indent=2))
sys.exit(0 if out["all_pass"] else 1)