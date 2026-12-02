import re
from math import isfinite

SERVER_NAME = re.compile(r"[a-z][a-z0-9-]{0,31}")
TOOL_NAME = re.compile(r"[a-z][a-z0-9_]{0,31}")
PROTOCOL = "2025-03-26"


def split_reference(value):
    if isinstance(value, str):
        tool, _, server = value.partition("@")
        if TOOL_NAME.fullmatch(tool) and SERVER_NAME.fullmatch(server):
            return tool, server
    return None


def valid_arguments(schema, values):
    if not isinstance(values, dict):
        return False
    properties = schema["properties"]
    if values.keys() - properties.keys() or set(schema["required"]) - values.keys():
        return False
    for key, value in values.items():
        rule = properties[key]
        if rule["type"] == "string":
            if not isinstance(value, str) or value not in rule["enum"]:
                return False
        elif (
            type(value) not in (int, float)
            or not rule["minimum"] <= value <= rule["maximum"]
            or not isfinite(value)
        ):
            return False
    return True
