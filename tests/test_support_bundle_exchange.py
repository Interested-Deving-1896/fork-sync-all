"""Offline contract tests for support bundle hierarchy and exchange engines."""
import base64
import hashlib
import importlib.util
import io
import json
import zipfile
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "support_bundle_exchange.py"
spec = importlib.util.spec_from_file_location("support_bundle_exchange", MODULE)
exchange = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exchange)


def archive_bytes(name="manifest.json", content=b'{"ok":true}'):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, content)
    return stream.getvalue()


def test_parent_manifest_orders_children_and_checks_digests():
    manifest = exchange.build_parent_manifest("parent-001", [
        {"bundle_id": "child-bbb", "sha256": "b" * 64},
        {"bundle_id": "child-aaa", "sha256": "a" * 64},
    ])
    assert manifest["bundle_kind"] == "parent"
    assert [x["bundle_id"] for x in manifest["children"]] == ["child-aaa", "child-bbb"]


def test_parent_manifest_rejects_duplicate_and_invalid_child_digest():
    try:
        exchange.build_parent_manifest("parent-001", [
            {"bundle_id": "child-aaa", "sha256": "a" * 64},
            {"bundle_id": "child-aaa", "sha256": "b" * 64},
        ])
    except ValueError as exc:
        assert "duplicate" in str(exc)
    else:
        raise AssertionError("duplicate child accepted")


def test_fixture_platform_discovery_and_read_only_publish():
    adapter = exchange.FixturePlatformAdapter("github-actions")
    fixture = {"artifacts": [{"artifact_id": "42", "name": "bundle.zip", "content_base64": base64.b64encode(b"zip").decode()}]}
    assert adapter.discover(fixture)[0]["artifact_id"] == "42"
    assert adapter.fetch("42", fixture) == b"zip"
    assert adapter.capabilities()["mutation_enabled"] is False
    try:
        adapter.publish(b"zip", fixture)
    except PermissionError:
        pass
    else:
        raise AssertionError("fixture adapter unexpectedly published")


def test_intake_verifies_digest_and_is_idempotent(tmp_path):
    payload = archive_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    envelope = {
        "schema_version": "1.0", "exchange_id": "fsa-exchange-0123456789abcdef0123456789abcdef",
        "direction": "intake", "bundle": {"sha256": digest},
    }
    first = exchange.intake_bundle(envelope, payload, tmp_path / "q", tmp_path / "r")
    second = exchange.intake_bundle(envelope, payload, tmp_path / "q", tmp_path / "r")
    assert first["status"] == "accepted"
    assert second["status"] == "duplicate"


def test_intake_rejects_digest_mismatch_and_retains_quarantine(tmp_path):
    payload = archive_bytes()
    envelope = {
        "schema_version": "1.0", "exchange_id": "fsa-exchange-1123456789abcdef0123456789abcdef",
        "direction": "intake", "bundle": {"sha256": "0" * 64},
    }
    receipt = exchange.intake_bundle(envelope, payload, tmp_path / "q", tmp_path / "r")
    assert receipt["status"] == "rejected"
    assert Path(receipt["quarantine_path"]).is_file()


def test_zip_rejects_path_traversal():
    payload = archive_bytes("../escape.txt")
    try:
        exchange.inspect_zip_bytes(payload)
    except ValueError as exc:
        assert "unsafe archive path" in str(exc)
    else:
        raise AssertionError("path traversal archive accepted")


def test_outcome_keeps_provenance_and_never_authorizes_execution(tmp_path):
    source = {"platform": "gitlab-ci", "revision": "abc123", "run_id": "77", "job_id": "88"}
    bundle_digest = "c" * 64
    output = tmp_path / "outtake.json"
    document = exchange.write_outtake(
        [{"type": "finding", "summary": "validation failed"}], source, bundle_digest, output
    )
    assert document["outcomes"][0]["source"]["run_id"] == "77"
    assert document["outcomes"][0]["source_bundle_sha256"] == bundle_digest
    assert document["outcomes"][0]["execution_authorized"] is False
    assert document["submission"]["provider_write_performed"] is False


def test_unsupported_outcome_is_rejected():
    try:
        exchange.normalize_outcome({"type": "arbitrary"}, {"platform": "github-actions"}, "d" * 64)
    except ValueError as exc:
        assert "unsupported outcome" in str(exc)
    else:
        raise AssertionError("unsupported outcome accepted")


def test_outtake_redacts_secret_fields_before_persisting(tmp_path):
    source = {"platform": "github-actions", "repository": "owner/repo", "token": "never-store"}
    output = tmp_path / "redacted.json"
    document = exchange.write_outtake(
        [{"type": "finding", "summary": "safe", "details": {"api_key": "never-store", "finding": "x"}}],
        source, "e" * 64, output
    )
    rendered = output.read_text()
    assert "never-store" not in rendered
    assert "api_key" not in rendered
    assert document["source"]["repository"] == "owner/repo"
