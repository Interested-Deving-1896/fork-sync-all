"""Integrity tests for the FSA #1011 denial-vector and source-graph fixtures.

These tests validate the machine-readable audit artifacts only. They do not
pretend to exercise a production authorization verifier; no such verifier is
claimed by this audit.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def _load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_negative_vectors_are_well_formed_and_fail_closed():
    data = _load("1011-writer-negative-vectors.json")
    assert data["contract"] == "fsa-1011-writer-negative-vectors"
    assert data["version"] == 1
    assert data["expected_default"] == "deny"
    cases = data["cases"]
    assert len(cases) >= 20
    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids))
    for case in cases:
        assert case["expected"] == "deny", case["id"]
        assert case["must_not_execute"] is True, case["id"]
        assert case["binding"]
        assert case["fault"]
        assert case["rejection_code"]


def test_negative_vectors_cover_each_required_security_family():
    cases = _load("1011-writer-negative-vectors.json")["cases"]
    ids = {case["id"] for case in cases}
    required = {
        "missing-decision", "explicit-deny", "unsigned-decision",
        "unknown-issuer", "invalid-signature", "wrong-actor",
        "wrong-provider", "wrong-host", "wrong-repository", "wrong-ref",
        "wrong-direction", "wrong-action", "changed-plan-digest",
        "expired-decision", "revoked-decision", "replayed-nonce",
        "stale-object-id", "dry-run-live-mismatch",
        "child-scope-escalation", "direct-adapter-bypass",
        "ambiguous-partial-write", "retry_after_uncertain_write",
    }
    assert required <= ids


def test_revision_pinned_graph_has_unique_valid_blob_pins():
    graph = _load("1011-writer-call-graph.json")
    assert graph["commit"] == "169bd0c5d390988ffe54bc022d400dc6b6eebaf0"
    assert graph["completeness"] == "bounded-reviewed-sample"
    nodes = graph["nodes"]
    paths = [node["path"] for node in nodes]
    assert len(paths) == len(set(paths))
    for node in nodes:
        assert re.fullmatch(r"[0-9a-f]{40}", node["blob_sha"]), node
        assert node["role"]


def test_revision_pinned_graph_contains_each_writer_transport_class():
    graph = _load("1011-writer-call-graph.json")
    roles = {node["role"] for node in graph["nodes"]}
    assert {
        "shared_http_writer", "provider_dispatch", "git_ref_writer",
        "force_ref_writer", "settings_writer", "gitlab_api_and_git_writer",
        "gitlab_maintenance_writer", "child_dispatch", "retry_dispatch",
        "credential_lifecycle_writer", "release_writer",
        "branch_delete_writer", "git_data_and_ref_writer",
    } <= roles


def test_graph_edges_resolve_to_pinned_nodes_or_explicit_external_writer_labels():
    graph = _load("1011-writer-call-graph.json")
    paths = {node["path"] for node in graph["nodes"]}
    external = {
        "provider_dispatch", "git_ref_writer", "provider_settings_writer",
        "gitlab_provider_writer", "provider_writer",
    }
    for edge in graph["edges"]:
        assert edge["from"] in paths, edge
        assert edge["to"] in paths or edge["to"] in external, edge
        assert edge["confidence"] == "reviewed"
