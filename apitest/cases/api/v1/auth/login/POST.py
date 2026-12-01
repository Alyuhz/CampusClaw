def test_login_session_matches_database(app):
    import jwt

    from apitest.guided_assistant_support import PREFIX, identity
    from campusclaw import db

    _client, headers = identity(app, "student-a")
    token = headers["Authorization"][7:]
    with app.app_context():
        payload = jwt.decode(token, app.config["JWT_SECRET"], algorithms=["HS256"])
        actor = db.get_active_session(payload["jti"])
        assert actor["username"] == "student-a" and actor["class_id"] == "class-a"
    bad = app.test_client().post(
        PREFIX + "/auth/login", json={"username": "student-a", "password": "bad"}
    )
    assert bad.status_code == 401 and bad.get_json()["data"] is None


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
