from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any


class ConfigurationError(ValueError):
    """Raised when a required external configuration value is missing."""


def _required(environ: dict[str, str], key: str) -> str:
    value = environ.get(key, "").strip()
    if not value:
        raise ConfigurationError(f"missing required environment variable: {key}")
    return value


def load_config(test_config: dict[str, Any] | None = None) -> dict[str, Any]:
    environ = dict(os.environ)
    supplied = test_config or {}

    def required(key: str, environment_key: str) -> str:
        value = supplied.get(key)
        if value is not None and str(value).strip():
            return str(value)
        return _required(environ, environment_key)

    config: dict[str, Any] = {
        "TELEMETRY_ENABLED": environ.get("TELEMETRY_ENABLED", "false").lower() == "true",
        "METRICS_TOKEN": environ.get("METRICS_TOKEN", ""),
        "SEARCH_CACHE_ENABLED": environ.get("SEARCH_CACHE_ENABLED", "false").lower() == "true",
        "COOKIE_SECURE": environ.get("COOKIE_SECURE", "true").lower() != "false",
        "SECRET_KEY": required("SECRET_KEY", "FLASK_SECRET_KEY"),
        "JWT_SECRET": required("JWT_SECRET", "JWT_SECRET_KEY"),
        "DATABASE_PATH": required("DATABASE_PATH", "DATABASE_PATH"),
        "APP_VERSION": required("APP_VERSION", "APP_VERSION"),
        "SEED_TEACHER_PASSWORD": required("SEED_TEACHER_PASSWORD", "SEED_TEACHER_PASSWORD"),
        "SEED_STUDENT_PASSWORD": required("SEED_STUDENT_PASSWORD", "SEED_STUDENT_PASSWORD"),
        "MCP_AUTH_TOKEN": environ.get("MCP_AUTH_TOKEN", "").strip(),
        "MCP_BASE_URL": environ.get("MCP_BASE_URL") or "http://mcp-demo:8090",
        "MCP_MAX_ROUNDS": int(environ.get("MCP_MAX_ROUNDS") or "2"),
        "MCP_MAX_CALLS": int(environ.get("MCP_MAX_CALLS") or "3"),
        "GLM_API_KEY": environ.get("GLM_API_KEY", "").strip(),
        "GLM_MODEL": (environ.get("GLM_MODEL") or "glm-4-flash").strip(),
        "GLM_TEMPERATURE": float(environ.get("GLM_TEMPERATURE") or "0.1"),
        "GLM_TIMEOUT_SECONDS": int(environ.get("GLM_TIMEOUT_SECONDS") or "15"),
        "SEARCH_RESULT_LIMIT": int(environ.get("SEARCH_RESULT_LIMIT") or "5"),
        "MAX_UPLOAD_BYTES": int(environ.get("MAX_UPLOAD_BYTES") or "1048576"),
        "TOKEN_TTL_SECONDS": int(environ.get("TOKEN_TTL_SECONDS") or "28800"),
    }
    if supplied:
        config.update(supplied)
    if len(config["JWT_SECRET"].encode()) < 32:
        raise ConfigurationError("JWT_SECRET_KEY must contain at least 32 bytes")

    if config["TELEMETRY_ENABLED"] and len(config["METRICS_TOKEN"].encode()) < 32:
        raise ConfigurationError("METRICS_TOKEN must contain at least 32 bytes when enabled")

    if not re.fullmatch(r"https?://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?", config["MCP_BASE_URL"]):
        raise ConfigurationError("MCP_BASE_URL must be a fixed HTTP origin")
    if not (1 <= config["MCP_MAX_ROUNDS"] <= 2 and 1 <= config["MCP_MAX_CALLS"] <= 3):
        raise ConfigurationError("MCP_MAX_ROUNDS must be 1–2 and MCP_MAX_CALLS must be 1–3")
    if config["MCP_AUTH_TOKEN"] and not re.fullmatch(r"[!-~]+", config["MCP_AUTH_TOKEN"]):
        raise ConfigurationError("MCP_AUTH_TOKEN must contain printable ASCII without spaces")
    database_path = Path(str(config["DATABASE_PATH"]))
    if not database_path.is_absolute():
        database_path = Path.cwd() / database_path
    config["DATABASE_PATH"] = database_path
    return config
