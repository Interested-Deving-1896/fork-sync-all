"""Tests for the offline mirror-chain topology contract."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from agnostic_mirror_chain_infrastructure import validate_topology  # noqa: E402


def node(node_id: str, role: str = "mirror", repository: str | None = None) -> dict:
    return {
        "id": node_id,
        "platform": "github",
        "namespace": "example",
        "repository": repository or node_id,
        "role": role,
    }


def edge(source: str, target: str, mode: str = "push") -> dict:
    return {"from": source, "to": target, "mode": mode, "allowed_refs": ["refs/heads/*"]}


def manifest() -> dict:
    return {
        "schema_version": 1,
        "mode": "declaration",
        "nodes": [node("source", "canonical_source"), node("mirror")],
        "edges": [edge("source", "mirror")],
    }


def test_example_manifest_is_valid_but_not_live_verified() -> None:
    path = ROOT / "config" / "agnostic-mirror-chain-infrastructure.example.json"
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "agnostic_mirror_chain_infrastructure.py"), "--json", str(path)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["valid"] is True
    assert payload["status"] == "declaration_valid_not_live_verified"
    assert payload["live_state_verified"] is False
    assert payload["writes_performed"] is False


def test_rejects_duplicate_node_id() -> None:
    data = manifest()
    data["nodes"].append(node("mirror"))
    assert any("duplicate node id" in error for error in validate_topology(data))


def test_rejects_duplicate_repository_coordinate() -> None:
    data = manifest()
    data["nodes"].append(node("other", repository="source"))
    data["edges"].append(edge("source", "other"))
    assert any("duplicate repository coordinate" in error for error in validate_topology(data))


def test_requires_exactly_one_canonical_source() -> None:
    data = manifest()
    data["nodes"][0]["role"] = "mirror"
    assert "exactly one canonical_source node is required" in validate_topology(data)


def test_rejects_unknown_fields_and_enum_values() -> None:
    data = manifest()
    data["nodes"][1]["credential"] = "secret"
    data["edges"][0]["mode"] = "force_push"
    errors = validate_topology(data)
    assert any("unknown field: credential" in error for error in errors)
    assert any("mode is unsupported" in error for error in errors)


def test_rejects_missing_edge_endpoint_and_self_edge() -> None:
    data = manifest()
    data["edges"] = [edge("source", "missing"), edge("mirror", "mirror")]
    errors = validate_topology(data)
    assert any("to must reference an existing node" in error for error in errors)
    assert any("cannot connect a node to itself" in error for error in errors)


def test_rejects_cycles() -> None:
    data = manifest()
    data["edges"].append(edge("mirror", "source"))
    assert any("must be acyclic" in error for error in validate_topology(data))


def test_rejects_disconnected_nodes() -> None:
    data = manifest()
    data["nodes"].append(node("orphan"))
    assert any("not reachable" in error for error in validate_topology(data))


def test_rejects_duplicate_edges_and_invalid_ref_patterns() -> None:
    data = manifest()
    data["edges"].append(edge("source", "mirror"))
    data["edges"][0]["allowed_refs"] = []
    errors = validate_topology(data)
    assert any("duplicate edge" in error for error in errors)
    assert any("allowed_refs" in error for error in errors)


def test_rejects_malformed_top_level_values_without_crashing() -> None:
    data = manifest()
    data["schema_version"] = True
    data["edges"][0]["allowed_refs"] = [None]
    errors = validate_topology(data)
    assert any("schema_version must be integer 1" in error for error in errors)
    assert any("allowed_refs" in error for error in errors)
