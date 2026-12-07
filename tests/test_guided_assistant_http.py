import http.client
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

import pytest

from apitest.guided_assistant_support import MATERIAL, QUESTION, frames
from scripts.delivery_common import ROOT, Client
from tests.ui_support import navigate


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert body["stream"] is True
        state = self.server.timeline
        state.append(("provider_start", time.monotonic()))
        question = json.loads(body["messages"][-1]["content"].split("\n学习数据：", 1)[1])[
            "question"
        ]
        if "上游未就绪" in question:
            self.send_error(503)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        if "上游损坏" in question:
            self.wfile.write(b"data: malformed\n\n")
            return
        slow = "测试等待" in question
        try:
            for delay, value in [
                (0.2, "先整理已知条件。"),
                (7 if slow else 1, "你能用哪条方法保持等式成立？"),
            ]:
                time.sleep(delay)
                unit = {"kind": "hint", "text": value, "references": [1]}
                chunk = json.dumps(unit, ensure_ascii=False) + "\n"
                frame = json.dumps(
                    {"choices": [{"delta": {"content": chunk}}]},
                    ensure_ascii=False,
                ).encode()
                line = b"data: " + frame + b"\n\n"
                # Split a UTF-8 character across upstream writes.
                cut = line.find("先".encode())
                cut = cut + 1 if cut >= 0 else len(line) // 2
                self.wfile.write(line[:cut])
                self.wfile.flush()
                self.wfile.write(line[cut:])
                self.wfile.flush()
                state.append(("provider_unit", time.monotonic()))
            self.wfile.write(b'data: {"usage":{"total_tokens":12},"choices":[]}\n\n')
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return


@pytest.fixture
def runtime(tmp_path):
    provider = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    provider.timeline = []
    thread = threading.Thread(target=provider.serve_forever, daemon=True)
    thread.start()
    (tmp_path / "guided_assistant_wsgi.py").write_text(
        """
import os
import urllib.request
from flask import request
from campusclaw import create_app
from campusclaw import streaming
original = urllib.request.urlopen
def fake_provider(request, **kwargs):
    assert request.full_url == 'https://open.bigmodel.cn/api/paas/v4/chat/completions'
    url = os.environ['GUIDED_ASSISTANT_PROVIDER']
    return original(urllib.request.Request(url, data=request.data), **kwargs)
streaming.urllib.request.urlopen = fake_provider
from campusclaw import db
finalize = db.finish_conversation
def faultable_finalize(run_id, state, status, content, usage=None):
    if state == 'completed':
        q = db.get_db().execute(
            "SELECT content FROM conversation_messages WHERE run_id=? AND role='user'", (run_id,)
        ).fetchone()
        if '写库失败' in q[0]:
            raise OSError('sandboxed database fault')
    return finalize(run_id, state, status, content, usage)
db.finish_conversation = faultable_finalize
app = create_app({"ASSISTANT_MODE_DECIDER": lambda *_args: "guided"})
@app.after_request
def worker(response):
    response.headers['X-Test-Worker'] = str(os.getpid())
    return response
""",
    )
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    password = secrets.token_urlsafe(20)
    env = {
        **os.environ,
        "APP_VERSION": "guided-assistant-test",
        "FLASK_SECRET_KEY": secrets.token_urlsafe(32),
        "JWT_SECRET_KEY": secrets.token_urlsafe(32),
        "SEED_TEACHER_PASSWORD": password,
        "SEED_STUDENT_PASSWORD": password,
        "DATABASE_PATH": str(tmp_path / "guided-assistant.sqlite3"),
        "COOKIE_SECURE": "false",
        "GLM_API_KEY": "isolated-provider-fixture",
        "GLM_MODEL": "fixture",
        "TELEMETRY_ENABLED": "true",
        "METRICS_TOKEN": secrets.token_urlsafe(32),
        "GUIDED_ASSISTANT_PROVIDER": f"http://127.0.0.1:{provider.server_port}",
        "PYTHONPATH": os.pathsep.join([str(tmp_path), str(ROOT)]),
    }
    with (tmp_path / "worker.log").open("w") as log:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "gunicorn",
                "--bind",
                f"127.0.0.1:{port}",
                "--workers",
                "2",
                "--timeout",
                "45",
                "guided_assistant_wsgi:app",
            ],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=log,
        )
        client = Client(f"http://127.0.0.1:{port}")
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    pytest.fail((tmp_path / "worker.log").read_text()[-3000:])
                try:
                    if client.request("/ready")[0] == 200:
                        break
                except OSError:
                    client.close()
                time.sleep(0.05)
            else:
                pytest.fail("Gunicorn did not become ready")
            yield port, password, provider
        finally:
            client.close()
            proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
            provider.shutdown()
            provider.server_close()
            thread.join(timeout=3)


def clients(runtime, *, material=MATERIAL):
    port, password, _provider = runtime
    url = f"http://127.0.0.1:{port}"
    teacher, student = Client(url), Client(url)
    teacher.login("teacher-a", password)
    status, _ = teacher.upload("一元方程方法", material)
    assert status == 201
    teacher.close()
    student.login("student-a", password)
    status, skills = student.request("/api/v1/skills")
    assert status == 200
    status, result = student.request(
        "/api/v1/conversations",
        "POST",
        {"skill_id": skills["data"]["items"][0]["id"]},
        headers=write_headers(student),
    )
    assert status == 201
    return student, result["data"]["id"]


def write_headers(client):
    status, body = client.request("/api/v1/auth/csrf")
    assert status == 200
    return {"X-CSRF-Token": body["data"]["csrf_token"]}


def open_turn(port, client, cid, question, message_id):
    headers = write_headers(client)
    headers.update(
        {
            "Authorization": f"Bearer {client.token}",
            "Cookie": "; ".join(m.OutputString(attrs=[]) for m in client.cookies.values()),
            "Content-Type": "application/json",
        }
    )
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    conn.request(
        "POST",
        f"/api/v1/conversations/{cid}/messages",
        json.dumps({"content": question, "client_message_id": message_id}),
        headers,
    )
    return conn, conn.getresponse()


def test_real_increment_and_cross_worker_conflict(runtime):
    port, password, provider = runtime
    student, cid = clients(runtime)
    other = Client(f"http://127.0.0.1:{port}")
    other.login("student-a", password)
    message_id = str(uuid4())
    conn, response = open_turn(port, student, cid, QUESTION, message_id)
    observed = []
    raw = bytearray()
    try:
        assert response.status == 200 and response.getheader("Content-Type").startswith(
            "text/event-stream"
        )
        path = f"/api/v1/conversations/{cid}/messages"
        blocked = {"content": QUESTION, "client_message_id": message_id}
        assert other.request(path, "POST", blocked, headers=write_headers(other))[0] == 409
        while line := response.readline():
            raw.extend(line)
            if line == b"event: delta\n":
                observed.append(time.monotonic())
        parsed = frames(raw)
        assert parsed[-1][0] == "done" and parsed[-1][1]["usage"] == {"total_tokens": 12}
        provider_units = [when for event, when in provider.timeline if event == "provider_unit"]
        assert len(observed) == len(provider_units) == 2
        assert observed[0] < provider_units[-1]
        status, detail = other.request(f"/api/v1/conversations/{cid}")
        assert status == 200 and detail["data"]["messages"][-1]["status"] == "completed"
        replay_conn, replay = open_turn(port, other, cid, QUESTION, message_id)
        try:
            assert frames(replay.read())[0][1]["replayed"] is True
        finally:
            replay.close()
            replay_conn.close()
        assert sum(event == "provider_start" for event, _ in provider.timeline) == 1
        print(
            f"HTTP first delta {observed[0] - provider.timeline[0][1]:.3f}s, "
            f"last upstream unit {provider_units[-1] - provider.timeline[0][1]:.3f}s"
        )
    finally:
        response.close()
        conn.close()
        student.close()
        other.close()


@pytest.mark.parametrize("worker_crash", [False, True])
def test_disconnect_and_crash_release_run(runtime, worker_crash):
    port, _password, _provider = runtime
    client, cid = clients(runtime, material=MATERIAL + " 方程测试等待仍需保持等式。")
    conn, response = open_turn(port, client, cid, "方程测试等待怎么做？", str(uuid4()))
    try:
        while response.readline() != b"event: delta\n":
            assert not response.isclosed()
        worker = int(response.getheader("X-Test-Worker"))
        if worker_crash:
            os.kill(worker, signal.SIGKILL)
        elif conn.sock is not None:
            conn.sock.shutdown(socket.SHUT_RDWR)
        response.close()
        conn.close()
        began = time.monotonic()
        deadline = began + (35 if worker_crash else 10)
        while time.monotonic() < deadline:
            status, data = client.request(f"/api/v1/conversations/{cid}")
            assert status == 200
            if data["data"]["messages"][-1]["status"] == "interrupted":
                break
            time.sleep(0.2)
        else:
            pytest.fail("conversation lease did not release after disconnect")
        print(f"worker_crash={worker_crash}, recovery={time.monotonic() - began:.2f}s")
        events = frames(
            send_followup(port, client, cid),
        )
        assert events[-1][0] == "done"
    finally:
        response.close()
        conn.close()
        client.close()


def test_network_and_final_commit_failure(runtime):
    port, _password, _provider = runtime
    client, cid = clients(runtime)
    try:
        for suffix, expected in [("上游未就绪", 503), ("上游损坏", 200), ("写库失败", 200)]:
            conn, response = open_turn(port, client, cid, "方程方法 " + suffix, str(uuid4()))
            try:
                assert response.status == expected
                body = response.read()
                if expected == 503:
                    assert json.loads(body)["code"] == 1500
                else:
                    events = [kind for kind, _ in frames(body)]
                    assert events[-1] == "error" and "done" not in events
                status, detail = client.request(f"/api/v1/conversations/{cid}")
                assert status == 200 and detail["data"]["messages"][-1]["status"] == "failed"
            finally:
                response.close()
                conn.close()
    finally:
        client.close()


def send_followup(port, client, cid):
    conn, response = open_turn(port, client, cid, QUESTION, str(uuid4()))
    try:
        assert response.status == 200
        return response.read()
    finally:
        response.close()
        conn.close()


def test_swagger_try_it_out_and_guided_ui(runtime):
    from playwright.sync_api import expect, sync_playwright

    port, password, _ = runtime
    root = f"http://127.0.0.1:{port}"
    chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    with sync_playwright() as playwright:
        options = {"executable_path": str(chrome)} if chrome.exists() else {}
        browser = playwright.chromium.launch(**options)
        swagger = browser.new_context()
        swagger.route(
            "**/*",
            lambda route: route.continue_()
            if route.request.url.startswith(root + "/")
            else route.abort(),
        )
        page = swagger.new_page()
        page.goto(root + "/swagger/")
        expect(page.locator(".opblock").first).to_be_visible()
        login = page.locator(".opblock").filter(
            has=page.locator('[data-path="/api/v1/auth/login"]')
        )
        login.locator(".opblock-summary-control").click()
        login.get_by_role("button", name="Try it out").click()
        login.locator("textarea").fill(json.dumps({"username": "teacher-a", "password": password}))
        with page.expect_response(lambda r: r.url.endswith("/auth/login")) as login_response:
            login.get_by_role("button", name="Execute").click()
        token = login_response.value.json()["data"]["token"]
        page.evaluate("(token) => ui.preauthorizeApiKey('bearerAuth', token)", token)
        prompt = page.locator(".opblock-put").filter(
            has=page.locator('[data-path="/api/v1/prompt"]')
        )
        prompt.locator(".opblock-summary-control").click()
        prompt.get_by_role("button", name="Try it out").click()
        for version in [1, 2]:
            prompt.locator("textarea").fill(
                json.dumps(
                    {
                        "body": f"第{version}次试调提示词",
                        "expected_version": version,
                    }
                )
            )
            with page.expect_response(lambda r: r.url.endswith("/prompt")) as saved:
                prompt.get_by_role("button", name="Execute").click()
            assert saved.value.status == 200
            assert saved.value.json()["data"]["version"] == version + 1
        teacher = Client(root)
        teacher.login("teacher-a", password)
        assert teacher.upload("Swagger 方程", MATERIAL)[0] == 201
        teacher.close()
        skill_result = swagger_try(
            page,
            "post",
            "/api/v1/skills",
            {
                "name": "Swagger 引导",
                "instructions": "先让学生梳理方法",
            },
        )
        assert skill_result.status == 201
        skill_id = skill_result.json()["data"]["id"]
        found = swagger_try(page, "get", "/api/v1/search", parameters={"q": "方程方法"})
        assert found.status == 200 and found.json()["data"]["items"][0]["title"] == "Swagger 方程"
        conversation = swagger_try(page, "post", "/api/v1/conversations", {"skill_id": skill_id})
        assert conversation.status == 201
        cid = conversation.json()["data"]["id"]
        streamed = swagger_try(
            page,
            "post",
            "/api/v1/conversations/{conversation_id}/messages",
            {"content": QUESTION, "client_message_id": str(uuid4())},
            parameters={"conversation_id": str(cid)},
        )
        assert streamed.status == 200 and frames(streamed.body())[-1][0] == "done"
        login.locator("textarea").fill(json.dumps({"username": "student-b", "password": password}))
        with page.expect_response(lambda r: r.url.endswith("/auth/login")) as student_login:
            login.get_by_role("button", name="Execute").click()
        page.evaluate(
            "(token) => ui.preauthorizeApiKey('bearerAuth', token)",
            student_login.value.json()["data"]["token"],
        )
        prompt.locator("textarea").fill(json.dumps({"body": "越权", "expected_version": 3}))
        with page.expect_response(lambda r: r.url.endswith("/prompt")) as denied:
            prompt.get_by_role("button", name="Execute").click()
        assert denied.value.status == 403
        foreign = swagger_try(
            page,
            "get",
            "/api/v1/conversations/{conversation_id}",
            parameters={"conversation_id": str(cid)},
        )
        assert foreign.status == 404
        assert page.evaluate("Object.keys(localStorage).length") == 0
        swagger.close()
        for size in ({"width": 1200, "height": 800}, {"width": 390, "height": 844}):
            context = browser.new_context(viewport=size)
            page = context.new_page()
            pending_prompt = []

            def hold_prompt(route, request, pending=pending_prompt):
                if request.method == "GET":
                    pending.append(route)
                else:
                    route.continue_()

            page.route("**/api/v1/prompt", hold_prompt)
            page.goto(root)
            login_page(page, "teacher-a", password)
            navigate(page, "解题助手")
            expect(page).to_have_url(root + "/?page=assistant")
            expect(page.locator("#class-prompt")).to_be_hidden()
            page.locator("#guidance-settings summary").click()
            expect(page.locator("#upload-form")).to_be_hidden()
            expect(page.locator("#guidance-status")).to_contain_text("正在载入配置")
            expect(page.locator("#class-prompt")).to_be_disabled()
            expect(page.locator("#prompt-form button")).to_be_disabled()
            expect(page.get_by_role("button", name="保存技能", exact=True)).to_be_disabled()
            if not pending_prompt:
                page.wait_for_event("request", predicate=lambda r: r.url.endswith("/api/v1/prompt"))
            pending_prompt.pop().continue_()
            expect(page.locator("#class-prompt")).to_be_enabled()
            page.locator("#class-prompt").fill("请学生说出等式的已知条件并讲出理由")
            page.locator("#prompt-form button").click()
            expect(page.locator("#guidance-status")).to_contain_text("已保存")
            page.locator("#skill-name").fill(f"课堂引导 {size['width']}")
            page.locator("#skill-instructions").fill("先问学生尝试过哪一步")
            page.get_by_role("button", name="保存技能", exact=True).click()
            expect(page.locator("#guidance-status")).to_contain_text("技能已保存")
            navigate(page, "班级资料")
            expect(page.locator("#class-prompt")).to_be_hidden()
            page.locator("#title").fill(f"方程讲义 {size['width']}")
            page.locator("#file").set_input_files(
                {
                    "name": "class.md",
                    "mimeType": "text/markdown",
                    "buffer": (MATERIAL + " 方程测试等待仍需保持等式。").encode(),
                }
            )
            page.locator("#upload-form button").click()
            expect(page.locator("#materials")).to_contain_text("方程讲义")
            if page.locator("#nav-toggle").is_visible():
                page.locator("#nav-toggle").click()
            page.locator("#logout").click()
            login_page(page, "student-a", password)
            navigate(page, "解题助手")
            expect(page.locator("#guidance-settings")).to_be_hidden()
            page.get_by_role("button", name="新建会话", exact=True).click()
            page.locator("#conversation-question").fill(QUESTION)
            page.locator("#conversation-send").click()
            answer = page.locator('.chat-message[data-role="assistant"]').last
            expect(answer).to_contain_text("先整理已知条件")
            expect(answer).to_contain_text("你能用哪条方法")
            expect(answer).to_contain_text("方程讲义")
            expect(page.locator("#conversation-send")).to_be_enabled()
            page.locator("#conversation-question").fill("方程测试等待怎么做？")
            page.locator("#conversation-send").click()
            expect(page.locator('.chat-message[data-role="assistant"]').last).to_contain_text(
                "先整理已知条件"
            )
            page.locator("#conversation-stop").click()
            expect(page.locator("#conversation-status")).to_contain_text("已停止")
            selected = page.locator("#conversation-list [aria-current=true]").get_attribute(
                "data-id"
            )
            page.reload()
            login_page(page, "student-a", password)
            expect(page.locator(f'#conversation-list button[data-id="{selected}"]')).to_have_count(
                1
            )
            page.locator(f'#conversation-list button[data-id="{selected}"]').click()
            expect(page.locator("#conversation-history")).to_contain_text("先整理已知条件")
            context.close()
        browser.close()


def swagger_try(page, method, path, body=None, parameters=None):
    operation = page.locator(f".opblock-{method}").filter(has=page.locator(f'[data-path="{path}"]'))
    operation.locator(".opblock-summary-control").click()
    operation.get_by_role("button", name="Try it out").click()
    if body is not None:
        operation.locator("textarea").fill(json.dumps(body))
    for name, value in (parameters or {}).items():
        operation.locator(f'tr[data-param-name="{name}"] input').fill(value)
        if "{" + name + "}" in path:
            path = path.replace("{" + name + "}", value)
    with page.expect_response(
        lambda r: r.request.method == method.upper() and r.url.split("?", 1)[0].endswith(path)
    ) as result:
        operation.get_by_role("button", name="Execute").click()
    return result.value


def login_page(page, username, password):
    from playwright.sync_api import expect

    expect(page.locator("#auth-card")).to_be_visible()
    page.locator("#username").fill(username)
    page.locator("#password").fill(password)
    page.locator("#login").click()
    expect(page.locator("#workspace")).to_be_visible()
