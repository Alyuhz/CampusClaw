import re

from flask import Blueprint, Response, g, request

from . import db
from .auth import auth_required
from .grade_import import MAX_BYTES, STUDENT_NUMBER, SUBJECTS, RowErrors, read_rows
from .guidance import invalid, json_fields, positive, string
from .http import api_response

bp = Blueprint("grades", __name__, url_prefix="/api/v1/grades")


def numeric(value, minimum, maximum):
    if not value or not re.fullmatch(r"[0-9]{1,19}", value):
        raise invalid()
    result = int(value)
    if not minimum <= result <= maximum:
        raise invalid()
    return result


def term(values, required):
    year, semester = values.get("year"), values.get("semester")
    if not required and year is None and semester is None:
        return None, None
    return numeric(year, 1900, 9999), numeric(semester, 1, 2)


def scope():
    raw = request.args.get("student_id")
    if raw is not None and g.user["role"] != "teacher":
        return db.grade_scope(g.user, 0)
    student_id = numeric(raw, 1, 2**63 - 1) if raw is not None else None
    return db.grade_scope(g.user, student_id)


def filters(allowed):
    if request.args.keys() - set(allowed) or any(
        len(request.args.getlist(key)) != 1 for key in request.args
    ):
        raise invalid()


def selected_subject():
    subject = request.args.get("subject")
    if subject is not None and subject not in SUBJECTS:
        raise invalid()
    return subject


@bp.get("/students")
@auth_required("teacher")
def students():
    return api_response({"items": db.grade_students(g.user["class_id"])})


@bp.post("/students/<int:student_id>/binding")
@auth_required("teacher")
def bind_student(student_id):
    data = json_fields(("student_number", "name"))
    number = string(data, "student_number", 1, 32)
    if not STUDENT_NUMBER.fullmatch(number):
        raise invalid()
    name = string(data, "name", 1, 64)
    return api_response(
        db.bind_grade_student(g.token_id, positive(student_id), number, name), status=201
    )


@bp.get("/template")
@auth_required("teacher")
def template():
    return Response(
        "\ufeff学号,姓名,科目,成绩\r\n",
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=grade-template.csv"},
    )


@bp.post("/exams")
@auth_required("teacher")
def import_exam():
    request.max_content_length = MAX_BYTES + 65536
    if set(request.form) != {"title", "year", "semester"} or any(
        len(request.form.getlist(key)) != 1 for key in request.form
    ):
        raise invalid()
    if set(request.files) != {"file"} or len(request.files.getlist("file")) != 1:
        raise invalid()
    title = string(request.form, "title", 1, 80)
    year, semester = term(request.form, required=True)
    try:
        rows = read_rows(request.files["file"])
        result = db.import_grades(g.token_id, g.event_id, title, year, semester, rows)
    except RowErrors as error:
        return api_response(
            {"errors": error.items, "error_count": error.count},
            code=1101,
            message="成绩文件有错误，整批未导入",
            status=400,
        )
    return api_response(result, status=201)


@bp.get("/terms")
@auth_required()
def terms():
    filters(("student_id",))
    return api_response(
        {"items": db.grade_terms(g.user["class_id"], scope()), "subjects": SUBJECTS}
    )


@bp.get("/history")
@auth_required()
def history():
    filters(("student_id", "year", "semester", "subject", "limit", "offset"))
    year, semester = term(request.args, required=False)
    limit = numeric(request.args.get("limit", "20"), 1, 100)
    offset = numeric(request.args.get("offset", "0"), 0, 2**63 - 1)
    items = db.grade_history(
        g.user["class_id"], scope(), year, semester, selected_subject(), limit + 1, offset
    )
    return api_response({"items": items[:limit], "has_more": len(items) > limit})


@bp.get("/analysis")
@auth_required()
def analysis():
    filters(("student_id", "year", "semester", "subject"))
    year, semester = term(request.args, required=True)
    rows = db.grade_analysis(g.user["class_id"], scope(), year, semester, selected_subject())
    return api_response({"items": rows})
