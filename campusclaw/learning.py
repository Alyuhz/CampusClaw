import json
from uuid import UUID

from flask import Blueprint, g, request

from . import db, learning_model
from .auth import auth_required
from .grade_import import SUBJECTS
from .grades import filters, numeric, selected_subject
from .guidance import invalid, json_fields, positive, string
from .http import ApiError, api_response
from .learning_evidence import ACTIVITIES, digest

bp = Blueprint("learning", __name__, url_prefix="/api/v1/learning")


def request_id(data):
    try:
        return str(UUID(string(data, "request_id", 36, 36)))
    except ValueError as error:
        raise invalid() from error


def note_values(data):
    subject = string(data, "subject", 1, 2)
    if subject not in SUBJECTS:
        raise invalid()
    tags = data.get("tags", [])
    if (
        not isinstance(tags, list)
        or len(tags) > 5
        or any(not isinstance(tag, str) or not 1 <= len(tag.strip()) <= 20 for tag in tags)
    ):
        raise invalid()
    status = data.get("status", "review")
    if status not in ("review", "mastered"):
        raise invalid()
    return {
        "subject": subject,
        "question": string(data, "question", 1, 4000),
        "own_answer": string(data, "own_answer", 0, 4000, ""),
        "cause": string(data, "cause", 0, 1000, ""),
        "tags": list(dict.fromkeys(tag.strip() for tag in tags)),
        "status": status,
    }


def public_generation(row, reveal=False):
    public = {key: row[key] for key in ("id", "kind", "status", "created_at")}
    public["model"] = row["model"]
    if row["kind"] == "advice":
        public.update(
            evidence=row["snapshot"],
            content=row["result"],
            scope=row["metadata"],
            activities=ACTIVITIES,
        )
        if row["status"] == "completed":
            current = db.learning_snapshot(g.token_id, **row["metadata"])
            public["stale"] = digest(current) != digest(row["snapshot"])
    elif row["kind"] == "practice" and row["status"] == "completed":
        result = row["result"]
        public.update(subject=result["subject"], question=result["question"])
        if reveal:
            public.update(answer=result["answer"], rubric=result["rubric"])
    elif row["kind"] == "feedback" and row["status"] == "completed":
        public["content"] = row["result"]
    return public


def generate_response(kind, data, snapshot, metadata):
    rid = request_id(data)
    row, created = db.reserve_generation(
        g.token_id, kind, rid, digest(metadata), snapshot, metadata
    )
    if created:
        try:
            result, usage, duration = learning_model.generate(kind, snapshot)
            content = learning_model.validate(kind, result, snapshot)
        except ApiError:
            db.finish_generation(g.token_id, kind, row["id"], None, g.event_id, {}, 0)
            raise
        state = db.finish_generation(
            g.token_id, kind, row["id"], content, g.event_id, usage, duration
        )
        if state != "completed":
            raise db._conflict("源错题已变化，请重新生成")
        row = db.read_generation(g.token_id, kind, row["id"])
    return api_response(public_generation(row), status=201 if created else 200)


@bp.get("/notes")
@auth_required("student")
def notes():
    filters(("subject", "status", "limit", "offset"))
    state = request.args.get("status")
    if state is not None and state not in ("review", "mastered"):
        raise invalid()
    limit = numeric(request.args.get("limit", "20"), 1, 100)
    offset = numeric(request.args.get("offset", "0"), 0, 2**63 - 1)
    items = db.list_notes(g.token_id, selected_subject(), state, limit + 1, offset)
    return api_response({"items": items[:limit], "has_more": len(items) > limit})


@bp.post("/notes")
@auth_required("student")
def create_note():
    data = json_fields(("subject", "question"), ("own_answer", "cause", "tags", "status"))
    return api_response(db.save_note(g.token_id, note_values(data)), status=201)


@bp.get("/notes/<int:note_id>")
@auth_required("student")
def note_detail(note_id):
    return api_response(db.read_note(g.token_id, positive(note_id)))


@bp.put("/notes/<int:note_id>")
@auth_required("student")
def update_note(note_id):
    data = json_fields(
        ("subject", "question", "expected_version"), ("own_answer", "cause", "tags", "status")
    )
    return api_response(
        db.save_note(
            g.token_id, note_values(data), positive(note_id), positive(data["expected_version"])
        )
    )


@bp.delete("/notes/<int:note_id>")
@auth_required("student")
def remove_note(note_id):
    data = json_fields(("expected_version",))
    db.delete_note(g.token_id, positive(note_id), positive(data["expected_version"]))
    return api_response({"deleted": True})


@bp.post("/advice")
@auth_required("student")
def advice():
    data = json_fields(("year", "semester", "request_id"), ("subject",))
    year, semester = data["year"], data["semester"]
    if type(year) is not int or not 1900 <= year <= 9999:
        raise invalid()
    if type(semester) is not int or semester not in (1, 2):
        raise invalid()
    subject = data.get("subject")
    if subject is not None and (not isinstance(subject, str) or subject not in SUBJECTS):
        raise invalid()
    metadata = {"year": year, "semester": semester, "subject": subject}
    snapshot = db.learning_snapshot(g.token_id, year, semester, subject)
    return generate_response("advice", data, snapshot, metadata)


@bp.get("/advice/<int:advice_id>")
@auth_required("student")
def advice_detail(advice_id):
    return api_response(
        public_generation(db.read_generation(g.token_id, "advice", positive(advice_id)))
    )


@bp.post("/advice/<int:advice_id>/conversation")
@auth_required("student")
def advice_conversation(advice_id):
    return api_response(
        {"conversation_id": db.link_advice_conversation(g.token_id, positive(advice_id))}
    )


@bp.get("/notes/<int:note_id>/practices")
@auth_required("student")
def practices(note_id):
    db.read_note(g.token_id, positive(note_id))
    return api_response(
        {"items": [public_generation(item) for item in db.list_practices(g.token_id, note_id)]}
    )


@bp.post("/notes/<int:note_id>/practices")
@auth_required("student")
def create_practice(note_id):
    data = json_fields(("request_id",))
    note = db.read_note(g.token_id, positive(note_id))
    snapshot = {
        key: note[key] for key in ("subject", "question", "own_answer", "cause", "tags", "version")
    }
    return generate_response("practice", data, snapshot, {"note_id": note_id})


@bp.get("/practices/<int:practice_id>")
@auth_required("student")
def practice_detail(practice_id):
    return api_response(
        public_generation(db.read_generation(g.token_id, "practice", positive(practice_id)))
    )


@bp.post("/practices/<int:practice_id>/feedback")
@auth_required("student")
def feedback(practice_id):
    data = json_fields(("request_id", "answer"))
    answer = string(data, "answer", 1, 4000)
    practice = db.read_generation(g.token_id, "practice", positive(practice_id))
    if practice["status"] != "completed":
        raise db._conflict("练习不可用")
    snapshot = {**practice["result"], "student_answer": answer}
    return generate_response(
        "feedback", data, snapshot, {"practice_id": practice_id, "student_answer": answer}
    )


@bp.get("/feedback/<int:feedback_id>")
@auth_required("student")
def feedback_detail(feedback_id):
    return api_response(
        public_generation(db.read_generation(g.token_id, "feedback", positive(feedback_id)))
    )


@bp.post("/practices/<int:practice_id>/solution")
@auth_required("student")
def solution(practice_id):
    practice = db.read_generation(g.token_id, "practice", positive(practice_id))
    if practice["status"] != "completed":
        raise db._conflict("练习不可用")
    return api_response(public_generation(practice, reveal=True))


@bp.get("/advice")
@auth_required("student")
def advice_list():
    items = []
    for row in db.list_advice(g.token_id):
        row["scope"] = json.loads(row.pop("metadata"))
        items.append(row)
    return api_response({"items": items})
