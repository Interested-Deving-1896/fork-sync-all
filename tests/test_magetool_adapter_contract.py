"""Draft 2020-12 contract tests for the offline MageTool adapter schemas."""
import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, ValidationError

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"
FIXTURES = ROOT / "DOCS" / "fixtures"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def request_schema():
    schema = load_json(SCHEMAS / "magetool-adapter-request.schema.json")
    Draft202012Validator.check_schema(schema)
    return schema


@pytest.fixture(scope="module")
def response_schema():
    schema = load_json(SCHEMAS / "magetool-adapter-response.schema.json")
    Draft202012Validator.check_schema(schema)
    return schema


def assert_valid(schema, instance):
    Draft202012Validator(schema).validate(instance)


def assert_invalid(schema, instance):
    assert list(Draft202012Validator(schema).iter_errors(instance))


def test_request_schema_and_positive_fixture(request_schema):
    assert_valid(request_schema, load_json(FIXTURES / "magetool-inventory-request.json"))


@pytest.mark.parametrize(
    ("mutate", "description"),
    [
        (lambda d: d.update(operation="execute-shell"), "unknown operation"),
        (lambda d: d.update(untrusted_path="/etc"), "caller-supplied path"),
        (lambda d: d["options"].update(network_access=True), "network enablement"),
        (lambda d: d["options"].update(write_access=True), "write enablement"),
        (lambda d: d["options"].update(redact_secrets=False), "redaction disablement"),
        (lambda d: d["workspace"].update(revision="../main"), "malformed revision"),
        (lambda d: d["limits"].update(max_files=10001), "excessive file limit"),
        (lambda d: d.update(unexpected=True), "unknown top-level property"),
    ],
)
def test_request_rejects_unsafe_or_unknown_values(request_schema, mutate, description):
    instance = load_json(FIXTURES / "magetool-inventory-request.json")
    mutate(instance)
    with pytest.raises(ValidationError):
        assert_valid(request_schema, instance)


def test_response_schema_and_positive_fixture(response_schema):
    assert_valid(response_schema, load_json(FIXTURES / "magetool-inventory-response.json"))


@pytest.mark.parametrize(
    ("mutate", "description"),
    [
        (lambda d: d["capabilities"].update(filesystem_write=True), "filesystem writes"),
        (lambda d: d["capabilities"].update(network=True), "network access"),
        (lambda d: d["capabilities"].update(provider_mutations=True), "provider mutations"),
        (lambda d: d["findings"].append({
            "rule_id": "secret.detected", "severity": "high",
            "message": "credential detected", "redacted": False
        }), "unredacted finding"),
        (lambda d: d.update(unexpected="value"), "unknown response property"),
        (lambda d: d["findings"].append({"rule_id": "path", "severity": "low", "message": "path", "redacted": True, "relative_path": "../outside"}), "path traversal"),
        (lambda d: d["diagnostics"].append("Sensitive detail: token=example"), "free-form diagnostic"),
    ],
)
def test_response_rejects_unsafe_or_unknown_values(response_schema, mutate, description):
    instance = load_json(FIXTURES / "magetool-inventory-response.json")
    mutate(instance)
    assert_invalid(response_schema, instance)


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "/etc/passwd",
        r"\\server\share",
        r"\Windows\System32",
        r"C:\Windows\System32",
    ],
)
def test_response_rejects_absolute_and_unc_paths(response_schema, unsafe_path):
    instance = load_json(FIXTURES / "magetool-inventory-response.json")
    instance["findings"].append({
        "rule_id": "path.absolute",
        "severity": "low",
        "message": "absolute path rejected",
        "redacted": True,
        "relative_path": unsafe_path,
    })
    assert_invalid(response_schema, instance)
