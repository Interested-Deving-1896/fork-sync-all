import io
import json
import unittest

from scripts.mcp_engine import (
    MCPError, SAFE_TOOLS, authorize_invocation, handle_message,
    validate_server_registration, validate_tool_arguments,
)


class RegistrationTests(unittest.TestCase):
    def valid(self):
        return {"id": "fixture-server", "transport": "stdio",
                "command": ["python3", "fixture.py"], "trust": "untrusted",
                "allowed_tools": ["read_status"]}

    def test_accepts_explicit_local_registration_without_launching(self):
        self.assertEqual(validate_server_registration(self.valid())["id"], "fixture-server")

    def test_rejects_remote_transport(self):
        item = self.valid()
        item["transport"] = "streamable_http"
        with self.assertRaises(MCPError):
            validate_server_registration(item)

    def test_rejects_environment_inheritance(self):
        item = self.valid()
        item["env"] = {"GH_TOKEN": "must-not-pass"}
        with self.assertRaises(MCPError):
            validate_server_registration(item)

    def test_rejects_trust_elevation(self):
        item = self.valid()
        item["trust"] = "trusted"
        with self.assertRaises(MCPError):
            validate_server_registration(item)


class SchemaAndPolicyTests(unittest.TestCase):
    def test_rejects_unknown_tool(self):
        response = handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                   "params": {"name": "shell", "arguments": {}}})
        self.assertEqual(response["error"]["code"], -32602)

    def test_rejects_extra_arguments(self):
        response = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                   "params": {"name": "list_engines", "arguments": {"path": "/"}}})
        self.assertIn("error", response)

    def test_discovery_tool_returns_only_static_engine_inventory(self):
        response = handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                   "params": {"name": "list_engines", "arguments": {}}})
        data = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual({e["id"] for e in data["engines"]}, {"agnostic_mcp", "fsa_as_mcp"})
        self.assertTrue(all(e["enabled"] is False for e in data["engines"]))

    def test_schema_enum_and_numeric_bounds_are_enforced(self):
        enum_tool = {"name": "mode", "inputSchema": {"type": "object",
                      "properties": {"mode": {"type": "string", "enum": ["read", "list"]}},
                      "required": ["mode"], "additionalProperties": False}}
        with self.assertRaises(MCPError):
            validate_tool_arguments(enum_tool, {"mode": "write"})
        bounded_tool = {"name": "count", "inputSchema": {"type": "object",
                         "properties": {"count": {"type": "integer", "minimum": 1, "maximum": 3}},
                         "required": ["count"], "additionalProperties": False}}
        with self.assertRaises(MCPError):
            validate_tool_arguments(bounded_tool, {"count": 4})

    def test_policy_adapter_missing_or_failing_denies(self):
        self.assertFalse(authorize_invocation(None, "local", "fixture", "read_status"))
        self.assertFalse(authorize_invocation(lambda _: (_ for _ in ()).throw(RuntimeError()),
                                              "local", "fixture", "read_status"))

    def test_policy_adapter_requires_exact_scoped_allow(self):
        allow = lambda _: {"decision": "allow", "scope": "repo:demo"}
        self.assertTrue(authorize_invocation(allow, "local", "fixture", "read_status", "repo:demo"))
        self.assertFalse(authorize_invocation(lambda _: {"decision": "allow"},
                                               "local", "fixture", "read_status"))

    def test_initialize_and_tools_list(self):
        init = handle_message({"jsonrpc": "2.0", "id": 4, "method": "initialize", "params": {}})
        self.assertIn("protocolVersion", init["result"])
        listed = handle_message({"jsonrpc": "2.0", "id": 5, "method": "tools/list"})
        self.assertEqual({x["name"] for x in listed["result"]["tools"]}, set(SAFE_TOOLS))


if __name__ == "__main__":
    unittest.main()
