from pathlib import Path

from flask import Blueprint, render_template, send_file

bp = Blueprint("api_docs", __name__)


@bp.get("/openapi.json")
def schema():
    return send_file(Path(__file__).with_name("openapi.json"), mimetype="application/json")


@bp.get("/swagger/")
def swagger():
    return render_template("swagger.html")
