import hashlib
import json
import re
from io import BytesIO
from uuid import uuid4

from flask import Blueprint, Response, current_app, g, request
from itsdangerous import BadData, URLSafeTimedSerializer
from openpyxl import Workbook

from . import db
from .auth import auth_required
from .grade_import import (
    MAX_BYTES,
    STUDENT_NUMBER,
    SUBJECTS,
    RowErrors,
    read_rows,
    read_upload,
    wide_rows,
)
from .guidance import invalid, json_fields, positive, string
from .http import ApiError, api_response, not_found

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


def batch_signer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="grade-import-preview")


def batch_file(required):
    request.max_content_length = MAX_BYTES + 512 * 1024
    if set(request.form) != set(required) or any(
        len(request.form.getlist(key)) != 1 for key in request.form
    ):
        raise invalid()
    if set(request.files) != {"file"} or len(request.files.getlist("file")) != 1:
        raise invalid()
    return read_upload(request.files["file"])


def row_error(error):
    return api_response(
        {"errors": error.items, "error_count": error.count},
        code=1101,
        message="成绩文件有错误，整批未导入",
        status=400,
    )


@bp.get("/batch/template/<format_name>")
@auth_required("teacher")
def batch_template(format_name):
    headers = ("学号", "姓名", *SUBJECTS)
    if format_name == "csv":
        result = "\ufeff" + ",".join(headers) + "\r\n"
        mime = "text/csv"
    elif format_name == "xlsx":
        book = Workbook()
        sheet = book.active
        sheet.title = "班级成绩"
        sheet.column_dimensions["A"].number_format = "@"
        sheet.append(headers)
        output = BytesIO()
        book.save(output)
        result = output.getvalue()
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        raise not_found()
    return Response(
        result,
        mimetype=mime,
        headers={
            "Content-Disposition": f"attachment; filename=class-grades.{format_name}",
        },
    )


@bp.post("/batch/preview")
@auth_required("teacher")
def batch_preview():
    suffix, raw = batch_file(("title", "year", "semester"))
    title = string(request.form, "title", 1, 80)
    year, semester = term(request.form, required=True)
    try:
        students, scores, missing = wide_rows(suffix, raw)
        roster, available = db.preview_grade_roster(g.user["class_id"], students)
    except RowErrors as error:
        return row_error(error)
    claim = {
        "id": uuid4().hex,
        "actor": g.user["id"],
        "class": g.user["class_id"],
        "exam": [title, year, semester],
        "digest": hashlib.sha256(raw).hexdigest(),
        "format": suffix,
        "roster": db.grade_roster_digest(roster),
    }
    return api_response(
        {
            "preview_token": batch_signer().dumps(claim),
            "students": list(roster.values()),
            "available": available,
            "student_count": len(students),
            "count": len(scores),
            "missing_count": missing,
        }
    )


@bp.post("/batch/confirm")
@auth_required("teacher")
def batch_confirm():
    suffix, raw = batch_file(("preview_token", "bindings"))
    try:
        claim = batch_signer().loads(request.form["preview_token"], max_age=900)
    except BadData as error:
        raise ApiError(code=1409, status=409, message="预览已失效，请重新预览") from error
    if claim["actor"] != g.user["id"] or claim["class"] != g.user["class_id"]:
        raise not_found()
    if claim["format"] != suffix or claim["digest"] != hashlib.sha256(raw).hexdigest():
        raise ApiError(code=1409, status=409, message="文件已变化，请重新预览")
    try:
        bindings = json.loads(request.form["bindings"])
        if not isinstance(bindings, dict) or len(bindings) > 5000:
            raise invalid()
        bindings = {key: positive(value) for key, value in bindings.items()}
    except (ValueError, RecursionError) as error:
        raise invalid() from error
    try:
        students, scores, _ = wide_rows(suffix, raw)
        result, created = db.confirm_grade_batch(
            g.token_id, g.event_id, claim, students, scores, bindings
        )
    except RowErrors as error:
        return row_error(error)
    return api_response(result, status=201 if created else 200)


@bp.get("/accounts/template/<format_name>")
@auth_required("teacher")
def account_template(format_name):
    headers = ("账号", *SUBJECTS)
    if format_name == "csv":
        result, mime = "\ufeff" + ",".join(headers) + "\r\n", "text/csv"
    elif format_name == "xlsx":
        book = Workbook()
        sheet = book.active
        sheet.title = "学生成绩"
        sheet.column_dimensions["A"].number_format = "@"
        sheet.append(headers)
        output = BytesIO()
        book.save(output)
        result, mime = (
            output.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        raise not_found()
    return Response(
        result,
        mimetype=mime,
        headers={"Content-Disposition": f"attachment; filename=account-grades.{format_name}"},
    )


@bp.post("/accounts/exams")
@auth_required("teacher")
def account_import():
    from uuid import UUID

    from .grade_import import account_rows

    suffix, raw = batch_file(("title", "year", "semester", "request_id"))
    title = string(request.form, "title", 1, 80)
    year, semester = term(request.form, required=True)
    try:
        rid = "accounts-" + str(UUID(string(request.form, "request_id", 36, 36)))
    except ValueError as error:
        raise invalid() from error
    digest = hashlib.sha256(json.dumps([title, year, semester]).encode() + raw).hexdigest()
    try:
        students, scores, missing = account_rows(suffix, raw)
        result, created = db.import_account_grades(
            g.token_id, g.event_id, rid, digest, title, year, semester, students, scores, missing
        )
    except RowErrors as error:
        return row_error(error)
    return api_response(result, status=201 if created else 200)
