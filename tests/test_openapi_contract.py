import hashlib
import json
import re

from scripts.delivery_common import ROOT


def test_schema_matches_route_map_and_security(app, client):
    result = client.get("/openapi.json")
    assert result.status_code == 200
    schema = result.get_json()
    assert schema["openapi"] == "3.0.3"
    actual = {
        (method.lower(), re.sub(r"<(?:[^:>]+:)?([^>]+)>", r"{\1}", rule.rule))
        for rule in app.url_map.iter_rules()
        if rule.endpoint not in {"static", "index"}
        for method in rule.methods - {"HEAD", "OPTIONS"}
    }
    declared = {(m, path) for path, items in schema["paths"].items() for m in items}
    assert actual == declared
    all_ids = []
    for path, operations in schema["paths"].items():
        for method, op in operations.items():
            all_ids.append(op["operationId"])
            if path == "/api/v1/auth/login":
                assert op["security"] == []
            elif path.startswith("/api/v1/"):
                assert "security" not in op and schema["security"] == [{"bearerAuth": []}]
                assert "401" in op["responses"]
                if method in {"post", "put", "delete"}:
                    assert any(
                        p["name"] == "X-CSRF-Token" and p["required"] for p in op["parameters"]
                    )
                    assert "403" in op["responses"]
    assert len(set(all_ids)) == len(actual)
    operation = schema["paths"]["/api/v1/conversations/{conversation_id}/messages"]["post"]
    assert "text/event-stream" in operation["responses"]["200"]["content"]
    assert all(
        status in operation["responses"] for status in ("400", "401", "403", "404", "409", "503")
    )


def test_swagger_local_assets_match_pinned_release(client):
    origin = json.loads((ROOT / "campusclaw/static/swagger/origin.json").read_text())
    page = client.get("/swagger/")
    assert page.status_code == 200 and b"/static/swagger/swagger-ui-bundle.js" in page.data
    for name, digest in origin["files_sha256"].items():
        asset = client.get("/static/swagger/" + name)
        assert asset.status_code == 200
        assert hashlib.sha256(asset.data).hexdigest() == digest
