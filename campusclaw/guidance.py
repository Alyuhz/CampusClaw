from flask import Blueprint, g, request

from . import db
from .auth import auth_required
from .http import ApiError, api_response

bp = Blueprint("guidance", __name__, url_prefix="/api/v1")


def invalid():
    return ApiError(code=1101, message="请求参数无效", status=400)


def json_fields(required, optional=()):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not set(required) <= data.keys():
        raise invalid()
    if data.keys() - set(required) - set(optional):
        raise invalid()
    return data


def string(data, name, minimum, maximum, default=None):
    value = data.get(name, default)
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise invalid()
    return value.strip()


def positive(value):
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise invalid()
    return value


@bp.get("/prompt")
@auth_required("teacher")
def read_prompt():
    return api_response(db.read_prompt(g.user["class_id"]))


@bp.put("/prompt")
@auth_required("teacher")
def update_prompt():
    data = json_fields(("body", "expected_version"))
    return api_response(
        db.save_prompt(
            g.token_id, string(data, "body", 1, 2000), positive(data["expected_version"])
        )
    )


@bp.get("/skills")
@auth_required()
def skills():
    return api_response({"items": db.list_skills(g.user["class_id"], g.user["role"] == "teacher")})


def skill_config(data):
    enabled = data.get("enabled", True)
    if type(enabled) is not bool:
        raise invalid()
    return {
        "name": string(data, "name", 1, 32),
        "instructions": string(data, "instructions", 1, 2000),
        "description": string(data, "description", 0, 200, ""),
        "trigger_terms": string(data, "trigger_terms", 0, 120, ""),
        "enabled": enabled,
        "type": data.get("type", "problem-guidance"),
        "tools": data.get("tools", ["knowledge_search"]),
    }


_SKILL_OPTIONAL = ("description", "trigger_terms", "enabled", "type", "tools")


@bp.post("/skills")
@auth_required("teacher")
def create_skill():
    data = json_fields(("name", "instructions"), _SKILL_OPTIONAL)
    return api_response(db.save_skill(g.token_id, skill_config(data)), status=201)


@bp.get("/skills/<int:skill_id>")
@auth_required("teacher")
def read_skill(skill_id):
    return api_response(db.get_skill(g.user["class_id"], positive(skill_id)))


@bp.put("/skills/<int:skill_id>")
@auth_required("teacher")
def update_skill(skill_id):
    data = json_fields(("name", "instructions", "expected_version"), _SKILL_OPTIONAL)
    return api_response(
        db.save_skill(
            g.token_id, skill_config(data), positive(skill_id), positive(data["expected_version"])
        )
    )
