import hashlib
import json
import queue
import re
import time
from threading import Event, Thread
from uuid import UUID

from flask import Blueprint, Response, current_app, g, request

from . import db, mcp_orchestration, streaming
from .auth import auth_required
from .guidance import invalid, json_fields, positive, string
from .http import ApiError, api_response
from .search import search

bp = Blueprint("conversations", __name__, url_prefix="/api/v1/conversations")


def pagination():
    try:
        if request.args.keys() - {"limit", "offset"}:
            raise ValueError
        limit, offset = int(request.args.get("limit", 20)), int(request.args.get("offset", 0))
        if not 1 <= limit <= 50 or not 0 <= offset <= 2**63 - 1:
            raise ValueError
    except ValueError as error:
        raise invalid() from error
    return limit, offset


@bp.get("")
@auth_required()
def listing():
    return api_response({"items": db.list_conversations(g.token_id, *pagination())})


@bp.post("")
@auth_required()
def create():
    data = json_fields(("skill_id",), ("title",))
    title = string(data, "title", 1, 80, "解题会话")
    return api_response(
        db.create_conversation(g.token_id, positive(data["skill_id"]), title), status=201
    )


@bp.get("/<int:conversation_id>")
@auth_required()
def detail(conversation_id):
    return api_response(
        db.conversation_detail(g.token_id, positive(conversation_id), *pagination())
    )


@bp.patch("/<int:conversation_id>")
@auth_required()
def rename(conversation_id):
    data = json_fields(("title", "expected_title"))
    title = string(data, "title", 1, 80)
    expected = string(data, "expected_title", 1, 80)
    if any(ord(char) < 32 or ord(char) == 127 for char in title):
        raise invalid()
    return api_response(
        db.rename_conversation(g.token_id, positive(conversation_id), title, expected, g.event_id)
    )


@bp.delete("/<int:conversation_id>")
@auth_required()
def delete(conversation_id):
    db.delete_conversation(g.token_id, positive(conversation_id))
    return api_response({"deleted": True})


def meta(run, replayed):
    return {
        **{
            key: run[key]
            for key in (
                "conversation_id",
                "assistant_message_id",
                "prompt_version",
                "skill_id",
                "skill_version",
            )
        },
        "run_id": run["id"],
        "degraded": bool(run["degraded"]),
        "replayed": replayed,
        **({"tools": json.loads(run["mcp_events"])} if run.get("mcp_events") else {}),
    }


def replay(run):
    return response(
        [
            streaming.sse("meta", meta(run, True), 1),
            streaming.sse("citations", {"items": json.loads(run["citations"])}, 2),
            streaming.sse("delta", {"text": run["content"]}, 3),
            streaming.sse(
                "done",
                {
                    "status": "completed",
                    "message_id": run["assistant_message_id"],
                    "usage": json.loads(run["usage"]) if run["usage"] else None,
                    "duration_ms": run["duration_ms"],
                },
                4,
            ),
        ]
    )


def response(body):
    return Response(body, mimetype="text/event-stream", headers={"X-Accel-Buffering": "no"})


def retrieve(class_id, question, history):
    limit = int(current_app.config["SEARCH_RESULT_LIMIT"])
    citations = search(class_id, question, limit)
    if citations:
        return citations
    if "方程" in question or re.search(r"[=＝]", question):
        citations = search(class_id, "方程", limit)
        if citations:
            return citations
    # Re-query with a prior topic for short follow-ups. Never reuse old results.
    for item in reversed(history):
        if item["role"] != "user":
            continue
        previous = item["content"]
        topic = "方程" if "方程" in previous or re.search(r"[=＝]", previous) else previous
        citations = search(class_id, f"{previous} {question}", limit)
        if not citations and topic != previous:
            citations = search(class_id, topic, limit)
        if citations:
            return citations
    return []


@bp.post("/<int:conversation_id>/messages")
@auth_required()
def send(conversation_id):
    conversation_id = positive(conversation_id)
    data = json_fields(("content", "client_message_id"))
    content = string(data, "content", 2, 500)
    try:
        message_id = str(UUID(string(data, "client_message_id", 36, 36)))
    except ValueError as error:
        raise invalid() from error
    session_id, class_id, event_id = g.token_id, g.user["class_id"], g.event_id
    digest = hashlib.sha256(content.encode()).hexdigest()
    setup = db.prepare_conversation(session_id, conversation_id, message_id, digest)
    if "replay" in setup:
        g.audit_operation = "conversations.replay"
        return replay(setup["replay"])
    model = bool(current_app.config["GLM_API_KEY"])
    mode = streaming.select_mode(content, setup["history"]) if model else "guided"
    setup["mode"] = mode
    if setup.get("learning_context"):
        limit = int(current_app.config["SEARCH_RESULT_LIMIT"])
        subjects = setup["learning_context"]["evidence"]["priorities"]
        citations = search(class_id, content, limit)
        if not citations and subjects:
            citations = search(class_id, " ".join(subjects), limit)
    elif mode == "direct":
        citations = []
    elif mode == "class_facts":
        citations = search(class_id, content, int(current_app.config["SEARCH_RESULT_LIMIT"]))
    else:
        citations = retrieve(class_id, content, setup["history"])
    if citations and setup.get("learning_context"):
        mode = "guided"
        setup["mode"] = mode
    visible_citations = streaming.safe_references(citations)
    run, replayed = db.reserve_conversation(
        session_id,
        conversation_id,
        message_id,
        digest,
        content,
        setup,
        visible_citations,
        not model,
        event_id,
    )
    if replayed:
        g.audit_operation = "conversations.replay"
        return replay(run)
    started = time.monotonic()
    refs = [
        item
        for item in setup["skill"]["tools"]
        if item != "knowledge_search" and mode != "class_facts"
    ]
    try:
        call_model = model and not refs and (mode != "class_facts" or citations)
        source = streaming.open_source(content, setup, citations) if call_model else None
    except ApiError as error:
        if citations:
            db.finish_conversation(run["id"], "failed", error.status, "")
            g.audit_operation = "conversations.preflight_failed"
            raise
        source = None
        run["degraded"] = True
    g.deferred_finalization = True
    stream = ConversationStream(run, session_id, event_id, content, visible_citations, source)
    stream.mode = mode
    if source is not None and mode == "direct":
        stream.retry = lambda: streaming.open_source(content, {**setup, "retry": True}, citations)
    if refs:
        stream.tool_request = (refs, setup, citations, model)
    result = response(stream.events(started))
    result.call_on_close(stream.close)
    return result


class ConversationStream:
    def __init__(self, run, session_id, event_id, question, citations, source):
        self.run = run
        self.session_id = session_id
        self.event_id = event_id
        self.question = question
        self.citations = citations
        self.source = source
        self.parts = []
        self.sequence = 0
        self.terminal = False
        self.tool_request = None
        self.mode = "guided"
        self.retry = None
        self.cancelled = Event()
        self.app = current_app._get_current_object()

    def emit(self, event, data):
        self.sequence += 1
        return streaming.sse(event, data, self.sequence)

    def finalize(self, state, status):
        usage = self.source.usage if self.source is not None else None
        with self.app.app_context():
            duration = db.finish_conversation(
                self.run["id"],
                state,
                status,
                "\n".join(self.parts),
                usage,
            )
        self.terminal = True
        return duration, usage

    def close(self):
        self.cancelled.set()
        if self.source is not None:
            self.source.close()
        try:
            if not self.terminal:
                self.finalize("interrupted", 499)
        except Exception:
            self.app.logger.error("conversation close could not finalize; lease recovery pending")
        finally:
            self.app.extensions["leases"].discard(self.event_id)

    def renew(self):
        with self.app.app_context():
            if not db.renew_conversation(self.run["id"], self.session_id):
                raise db._conflict("会话生成已结束")

    def tool_phase(self):
        refs, setup, citations, model = self.tool_request
        run = mcp_orchestration.ToolRun(self.run, self.session_id, refs, self.cancelled)
        result = queue.Queue(maxsize=1)

        def work():
            try:
                with self.app.app_context():
                    messages = mcp_orchestration.orchestrate(
                        run, self.question, setup, citations, model
                    )
                    if model and not self.cancelled.is_set():
                        try:
                            self.source = streaming.open_source(
                                self.question, setup, citations, messages
                            )
                        except ApiError:
                            self.source = None
                        if self.cancelled.is_set() and self.source is not None:
                            self.source.close()
                result.put(None)
            except Exception as error:
                result.put(error)

        Thread(target=work, daemon=True, name="campusclaw-tools").start()
        deadline = time.monotonic() + 32
        while time.monotonic() < deadline:
            try:
                error = result.get(timeout=5)
            except queue.Empty:
                self.renew()
                yield ": heartbeat\n\n"
                continue
            if error is not None:
                raise error
            yield self.emit("meta", {**meta(self.run, False), "tools": run.events})
            return
        raise streaming.model_error()

    def events(self, started):
        heartbeat_at = started + 5
        fallback = streaming.fallback(self.question, self.citations)
        if self.mode == "class_facts" and not self.citations:
            fallback = iter(
                (
                    {
                        "kind": "hint",
                        "text": "本班资料中没有找到相关依据，请补充讲义或向老师确认。",
                        "references": [],
                    },
                )
            )
        elif self.run.get("degraded") and not self.citations:
            fallback = iter(
                (
                    {
                        "kind": "hint",
                        "text": "模型暂不可用，请稍后重试。",
                        "references": [],
                    },
                )
            )
        length = 0
        try:
            self.renew()
            yield self.emit("meta", meta(self.run, False))
            yield self.emit("citations", {"items": self.citations})
            if self.tool_request:
                yield from self.tool_phase()
                started = time.monotonic()
                heartbeat_at = started + 5
            while True:
                now = time.monotonic()
                timeout_at = started + (90 if self.parts else 15)
                if now >= timeout_at:
                    raise streaming.model_error()
                if now >= heartbeat_at:
                    self.renew()
                    heartbeat_at = time.monotonic() + 5
                    yield ": heartbeat\n\n"
                    continue
                try:
                    unit = (
                        self.source.next(min(heartbeat_at, timeout_at) - now)
                        if self.source is not None
                        else next(fallback, None)
                    )
                except queue.Empty:
                    continue
                if unit is None:
                    break
                try:
                    if isinstance(unit, ApiError):
                        raise unit
                    value = streaming.validate_unit(
                        unit, len(self.citations), direct=self.mode == "direct"
                    )
                    if streaming.is_echo(self.question, value):
                        if not self.parts and self.retry and time.monotonic() < timeout_at:
                            self.source.close()
                            retry, self.retry = self.retry, None
                            with self.app.app_context():
                                self.source = retry()
                            continue
                        raise streaming.policy_error()
                except ApiError:
                    if self.mode == "direct" or self.citations or self.parts or self.source is None:
                        raise
                    self.source.close()
                    self.source = None
                    yield self.emit("meta", {**meta(self.run, False), "degraded": True})
                    continue
                # A queued model item cannot bypass a heartbeat/identity deadline.
                if time.monotonic() >= heartbeat_at:
                    self.renew()
                    heartbeat_at = time.monotonic() + 5
                text = ("\n" if self.parts else "") + value
                length += len(text)
                if length > 6000:
                    raise streaming.policy_error()
                self.parts.append(value)
                yield self.emit("delta", {"text": text})
            if not self.parts:
                raise streaming.model_error()
            duration, usage = self.finalize("completed", 200)
            if duration is None:
                raise db._conflict("会话生成已结束")
            yield self.emit(
                "done",
                {
                    "status": "completed",
                    "message_id": self.run["assistant_message_id"],
                    "duration_ms": duration,
                    "usage": usage,
                },
            )
        except Exception as error:
            known = error if isinstance(error, ApiError) else streaming.model_error()
            status = "interrupted" if known.status == 401 else "failed"
            try:
                if not self.terminal:
                    self.finalize(status, known.status)
            except Exception:
                self.app.logger.error("conversation finalization unavailable")
            yield self.emit(
                "error",
                {
                    "status": status,
                    "http_status": known.status,
                    "code": known.code,
                    "message": known.message,
                },
            )
        finally:
            self.close()
