#!/usr/bin/env python3
"""Fail-closed, stdlib-only MCP foundations for FSA.

This module deliberately implements only a local stdio discovery server and
offline client-side registration/schema validation. It does not connect to
remote servers or invoke repository/provider operations.
"""
from __future__ import annotations

import json
import math
import re
import sys
from typing import Any, Callable

PROTOCOL_VERSION = "2025-03-26"
MAX_MESSAGE_BYTES = 1_048_576
MAX_OUTPUT_BYTES = 65_536
SERVER_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
SAFE_TOOLS = {
    "list_engines": {
        "description": "List the two FSA MCP engine roles and their disabled-by-default state.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    "list_capabilities": {
        "description": "List capability groups and their current default-deny availability.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    "get_policy_summary": {
        "description": "Return a non-sensitive summary of the MCP authorization boundary.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
}
ENGINE_DATA = [
    {"id": "agnostic_mcp", "role": "client", "enabled": False, "mode": "inventory_only"},
    {"id": "fsa_as_mcp", "role": "server", "enabled": False, "mode": "read_only"},
]
CAPABILITY_DATA = [
    {"group": "discovery_read", "available": True, "operations": ["list_engines", "list_capabilities", "get_policy_summary"]},
    {"group": "repository_read", "available": False, "operations": ["list_repositories", "get_repository_metadata"]},
    {"group": "workflow_read", "available": False, "operations": ["list_workflows", "get_workflow_status"]},
    {"group": "mutations", "available": False, "operations": ["create_branch", "create_pull_request", "update_pull_request"]},
    {"group": "privileged_operations", "available": False, "operations": ["merge_pull_request", "dispatch_protected_workflow", "mirror_write", "release", "deploy", "credential_rotation"]},
]


class MCPError(ValueError):
    """Invalid or unsafe MCP input."""


def validate_server_registration(registration: dict[str, Any]) -> dict[str, Any]:
    """Validate an explicit local stdio registration; never launches it."""
    if not isinstance(registration, dict):
        raise MCPError("registration must be an object")
    server_id = registration.get("id")
    if not isinstance(server_id, str) or not SERVER_ID_RE.fullmatch(server_id):
        raise MCPError("invalid server id")
    if registration.get("transport") != "stdio":
        raise MCPError("only local stdio registrations are supported by this prototype")
    command = registration.get("command")
    if not isinstance(command, list) or not command or not all(
        isinstance(part, str) and part and "\x00" not in part for part in command
    ):
        raise MCPError("command must be a non-empty string array")
    if registration.get("trust", "untrusted") != "untrusted":
        raise MCPError("server trust cannot be elevated by registration metadata")
    allowed = registration.get("allowed_tools")
    if not isinstance(allowed, list) or not all(
        isinstance(name, str) and name and len(name) <= 128 for name in allowed
    ):
        raise MCPError("allowed_tools must be an explicit string array")
    if len(set(allowed)) != len(allowed):
        raise MCPError("allowed_tools must not contain duplicates")
    if "env" in registration:
        raise MCPError("environment inheritance/overrides are not supported")
    return {"id": server_id, "transport": "stdio", "command": list(command),
            "trust": "untrusted", "allowed_tools": list(allowed)}


def _validate_schema(schema: Any, depth: int = 0) -> None:
    """Accept a deliberately small JSON Schema subset; reject unknown keywords."""
    if depth > 16 or not isinstance(schema, dict):
        raise MCPError("schema must be an object within the depth limit")
    allowed = {"type", "properties", "required", "additionalProperties", "items",
               "enum", "minimum", "maximum", "minLength", "maxLength"}
    if set(schema) - allowed:
        raise MCPError("unsupported schema keyword")
    typ = schema.get("type")
    if typ not in {"object", "array", "string", "number", "integer", "boolean"}:
        raise MCPError("unsupported or missing schema type")
    if typ == "object":
        props = schema.get("properties", {})
        if not isinstance(props, dict) or not all(isinstance(k, str) for k in props):
            raise MCPError("object properties must be a mapping")
        for child in props.values():
            _validate_schema(child, depth + 1)
        required = schema.get("required", [])
        if not isinstance(required, list) or not all(k in props for k in required):
            raise MCPError("required must reference declared properties")
        if schema.get("additionalProperties", False) is not False:
            raise MCPError("additionalProperties must be false")
    if typ == "array" and "items" in schema:
        _validate_schema(schema["items"], depth + 1)
    if "enum" in schema and (not isinstance(schema["enum"], list) or not schema["enum"]):
        raise MCPError("enum must be a non-empty array")


def _matches(value: Any, schema: dict[str, Any]) -> bool:
    typ = schema["type"]
    if "enum" in schema and value not in schema["enum"]:
        return False
    if typ == "object":
        if not isinstance(value, dict):
            return False
        props = schema.get("properties", {})
        if any(k not in props for k in value):
            return False
        if any(k not in value for k in schema.get("required", [])):
            return False
        return all(_matches(v, props[k]) for k, v in value.items())
    if typ == "array":
        return isinstance(value, list) and ("items" not in schema or all(_matches(v, schema["items"]) for v in value))
    if typ == "string":
        return isinstance(value, str) and len(value) >= schema.get("minLength", 0) and len(value) <= schema.get("maxLength", 2**31)
    if typ == "boolean":
        return isinstance(value, bool)
    if typ == "integer":
        valid = isinstance(value, int) and not isinstance(value, bool)
    elif typ == "number":
        valid = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    else:
        return False
    return valid and value >= schema.get("minimum", float("-inf")) and value <= schema.get("maximum", float("inf"))


def validate_tool_definition(tool: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(tool, dict) or not isinstance(tool.get("name"), str):
        raise MCPError("tool definition requires a name")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", tool["name"]):
        raise MCPError("invalid tool name")
    schema = tool.get("inputSchema")
    _validate_schema(schema)
    return {"name": tool["name"], "inputSchema": schema}


def validate_tool_arguments(tool: dict[str, Any], arguments: Any) -> dict[str, Any]:
    definition = validate_tool_definition(tool)
    if not isinstance(arguments, dict) or not _matches(arguments, definition["inputSchema"]):
        raise MCPError("tool arguments do not match the advertised schema")
    return arguments


def authorize_invocation(policy: Callable[[dict[str, Any]], Any] | None,
                         identity: str, server_id: str, tool_name: str,
                         scope: str | None = None) -> bool:
    """Fail closed unless a future #1011 adapter returns an exact allow decision."""
    if not callable(policy) or not identity or not server_id or not tool_name:
        return False
    try:
        decision = policy({"identity": identity, "server_id": server_id,
                           "tool": tool_name, "scope": scope})
    except Exception:
        return False
    return isinstance(decision, dict) and decision == {"decision": "allow", "scope": scope}


def _tool_result(name: str) -> dict[str, Any]:
    if name == "list_engines":
        return {"engines": ENGINE_DATA}
    if name == "list_capabilities":
        return {"capabilities": CAPABILITY_DATA}
    if name == "get_policy_summary":
        return {"authority": "FSA Global Authorization Gate (#1011)",
                "default": "deny", "mutations": "disabled",
                "privileged_operations": "separately gated",
                "runtime_activation": False}
    raise MCPError("unknown tool")


def _response(request_id: Any, result: Any = None, error: dict[str, Any] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"jsonrpc": "2.0", "id": request_id}
    if error is not None:
        payload["error"] = error
    else:
        payload["result"] = result
    return payload


def handle_message(message: Any) -> dict[str, Any] | None:
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _response(None, error={"code": -32600, "message": "Invalid Request"})
    method = message.get("method")
    request_id = message.get("id")
    params = message.get("params") or {}
    if not isinstance(method, str) or not isinstance(params, dict):
        return _response(request_id, error={"code": -32600, "message": "Invalid Request"})
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return _response(request_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "fork-sync-all", "version": "0.1.0"},
            "instructions": "Discovery-only prototype. Repository and provider operations are not exposed."
        })
    if method == "ping":
        return _response(request_id, {})
    if method == "tools/list":
        return _response(request_id, {"tools": [
            {"name": name, **definition} for name, definition in SAFE_TOOLS.items()
        ]})
    if method == "tools/call":
        name = params.get("name")
        if name not in SAFE_TOOLS:
            return _response(request_id, error={"code": -32602, "message": "Unknown tool"})
        try:
            arguments = validate_tool_arguments({"name": name, **SAFE_TOOLS[name]}, params.get("arguments", {}))
            result = _tool_result(name)
            encoded = json.dumps(result, separators=(",", ":")).encode("utf-8")
            if len(encoded) > MAX_OUTPUT_BYTES:
                raise MCPError("output exceeds configured limit")
            return _response(request_id, {"content": [{"type": "text", "text": json.dumps(result)}],
                                          "isError": False})
        except MCPError as exc:
            return _response(request_id, error={"code": -32602, "message": str(exc)})
    return _response(request_id, error={"code": -32601, "message": "Method not found"})


def serve_stdio(stdin: Any = sys.stdin, stdout: Any = sys.stdout) -> None:
    """Serve newline-delimited JSON-RPC on stdio; diagnostics never go to stdout."""
    for raw in stdin.buffer:
        if len(raw) > MAX_MESSAGE_BYTES:
            print(json.dumps(_response(None, error={"code": -32700, "message": "Message too large"})),
                  file=stdout)
            stdout.flush()
            continue
        try:
            message = json.loads(raw)
            response = handle_message(message)
        except (json.JSONDecodeError, UnicodeDecodeError):
            response = _response(None, error={"code": -32700, "message": "Parse error"})
        if response is not None:
            stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
            stdout.flush()


if __name__ == "__main__":
    serve_stdio()
