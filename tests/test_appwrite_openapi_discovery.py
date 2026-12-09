"""Tests for offline, version-pinned Appwrite OpenAPI discovery."""
import hashlib
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "appwrite_openapi_discovery.py"
spec = importlib.util.spec_from_file_location("appwrite_openapi_discovery", MODULE)
discovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(discovery)


def fixture():
    return {
        "openapi": "3.0.3",
        "info": {"title": "Appwrite API", "version": "2.7.2"},
        "paths": {
            "/v1/account": {
                "get": {
                    "operationId": "accountGet",
                    "tags": ["account"],
                    "x-appwrite": {"platforms": ["client", "server"]},
                },
                "post": {
                    "operationId": "accountCreate",
                    "tags": ["account"],
                    "x-appwrite": {"platforms": ["client", "server"]},
                },
                "delete": {
                    "operationId": "accountDelete",
                    "tags": ["account"],
                    "x-appwrite": {"platforms": ["console"]},
                },
            },
            "/v1/databases": {
                "get": {
                    "operationId": "databaseList",
                    "tags": ["databases"],
                    "x-appwrite": {"platforms": ["server"]},
                }
            },
        },
    }


def test_discovers_only_server_operations_and_marks_get_as_candidate():
    report = discovery.discover_spec(
        fixture(), expected_version="2.7.2", spec_sha256="a" * 64
    )
    assert report["operation_count"] == 3
    assert report["read_only_method_candidates"] == 2
    assert set(report["services"]) == {"account", "databases"}
    account_ops = report["services"]["account"]["operations"]
    assert [item["method"] for item in account_ops] == ["GET", "POST"]
    assert account_ops[0]["read_only_method_candidate"] is True
    assert account_ops[1]["read_only_method_candidate"] is False
    assert all(item["execution_status"] == "not_executable" for item in account_ops)


def test_discovery_never_claims_runtime_capability_or_execution():
    report = discovery.discover_spec(
        fixture(), expected_version="2.7.2", spec_sha256="b" * 64
    )
    assert report["runtime_capability_state"] == "unknown"
    assert report["network_accessed"] is False
    assert report["credentials_loaded"] is False
    assert report["operations_executed"] is False
    assert report["mutations_performed"] is False


def test_spec_version_must_match_exactly():
    try:
        discovery.discover_spec(
            fixture(), expected_version="2.6.0", spec_sha256="a" * 64
        )
    except discovery.SpecError as exc:
        assert "does not match" in str(exc)
    else:
        raise AssertionError("mismatched spec version was accepted")


def test_invalid_digest_and_non_openapi_documents_are_rejected():
    for document, digest in ((fixture(), "not-a-digest"), ({"swagger": "2.0"}, "a" * 64)):
        try:
            discovery.discover_spec(
                document, expected_version="2.7.2", spec_sha256=digest
            )
        except discovery.SpecError:
            pass
        else:
            raise AssertionError("invalid specification input was accepted")


def test_unclassified_operations_remain_visible_without_invented_service_mapping():
    document = fixture()
    document["paths"]["/v1/other"] = {
        "get": {"operationId": "unclassified", "x-appwrite": {"platforms": ["server"]}}
    }
    report = discovery.discover_spec(
        document, expected_version="2.7.2", spec_sha256=hashlib.sha256(b"fixture").hexdigest()
    )
    assert report["services"]["untagged"]["operation_count"] == 1


def test_malformed_appwrite_platform_metadata_fails_closed():
    for extension in (None, [], {"platforms": "server"}, {"platforms": ["server", 7]}, {"platforms": [""]}):
        document = fixture()
        document["paths"]["/v1/bad"] = {
            "get": {"operationId": "bad", "x-appwrite": extension}
        }
        try:
            discovery.discover_spec(
                document, expected_version="2.7.2", spec_sha256="c" * 64
            )
        except discovery.SpecError as exc:
            assert "x-appwrite" in str(exc)
        else:
            raise AssertionError(f"malformed platform metadata was silently accepted: {extension!r}")


def test_operations_without_appwrite_extension_remain_non_server_operations():
    document = fixture()
    document["paths"]["/v1/third-party"] = {
        "get": {"operationId": "external"}
    }
    report = discovery.discover_spec(
        document, expected_version="2.7.2", spec_sha256="d" * 64
    )
    assert report["operation_count"] == 3
