#!/usr/bin/env python3
"""Offline validator for provider-neutral mirror-chain topology declarations."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import deque
from pathlib import Path
from typing import Any

PLATFORMS = {"github", "gitlab", "gitea", "forgejo", "codeberg"}
ROLES = {"canonical_source", "mirror"}
MODES = {"push", "pull", "proposal_only"}
IDENTIFIER = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+$")
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "config" / "agnostic-mirror-chain-infrastructure.example.json"


class TopologyError(ValueError):
    """Raised when a topology declaration cannot be loaded."""


def validate_topology(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["manifest root must be an object"]
    _unknown(data, {"schema_version", "mode", "nodes", "edges"}, "manifest", errors)
    if type(data.get("schema_version")) is not int or data.get("schema_version") != 1:
        errors.append("schema_version must be integer 1")
    if data.get("mode") != "declaration":
        errors.append("mode must be 'declaration'")

    nodes = data.get("nodes")
    if not isinstance(nodes, list) or len(nodes) < 2:
        errors.append("nodes must be an array with at least two entries")
        nodes = []
    node_ids: set[str] = set()
    coordinates: set[tuple[str, str, str]] = set()
    canonical: list[str] = []
    for index, node in enumerate(nodes):
        label = f"nodes[{index}]"
        if not isinstance(node, dict):
            errors.append(f"{label} must be an object")
            continue
        _unknown(node, {"id", "platform", "namespace", "repository", "role"}, label, errors)
        node_id = node.get("id")
        if not isinstance(node_id, str) or not IDENTIFIER.fullmatch(node_id):
            errors.append(f"{label}.id must be a valid identifier")
        elif node_id in node_ids:
            errors.append(f"duplicate node id: {node_id}")
        else:
            node_ids.add(node_id)
        platform = node.get("platform")
        namespace = node.get("namespace")
        repository = node.get("repository")
        role = node.get("role")
        if not isinstance(platform, str) or platform not in PLATFORMS:
            errors.append(f"{label}.platform is unsupported")
        if not isinstance(namespace, str) or not namespace.strip():
            errors.append(f"{label}.namespace must be a non-empty string")
        if not isinstance(repository, str) or not REPOSITORY.fullmatch(repository):
            errors.append(f"{label}.repository is invalid")
        if not isinstance(role, str) or role not in ROLES:
            errors.append(f"{label}.role is unsupported")
        elif role == "canonical_source" and isinstance(node_id, str):
            canonical.append(node_id)
        if (
            isinstance(platform, str) and platform in PLATFORMS
            and isinstance(namespace, str) and namespace.strip()
            and isinstance(repository, str) and REPOSITORY.fullmatch(repository)
        ):
            coordinate = (platform, namespace, repository)
            if coordinate in coordinates:
                errors.append(f"duplicate repository coordinate: {'/'.join(coordinate)}")
            coordinates.add(coordinate)
    if len(canonical) != 1:
        errors.append("exactly one canonical_source node is required")

    edges = data.get("edges")
    if not isinstance(edges, list) or not edges:
        errors.append("edges must be a non-empty array")
        edges = []
    edge_keys: set[tuple[str, str, str, tuple[str, ...]]] = set()
    adjacency: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
    incoming: dict[str, int] = {node_id: 0 for node_id in node_ids}
    for index, edge in enumerate(edges):
        label = f"edges[{index}]"
        if not isinstance(edge, dict):
            errors.append(f"{label} must be an object")
            continue
        _unknown(edge, {"from", "to", "mode", "allowed_refs"}, label, errors)
        source, target, mode, refs = (
            edge.get("from"), edge.get("to"), edge.get("mode"), edge.get("allowed_refs")
        )
        if not isinstance(source, str) or source not in node_ids:
            errors.append(f"{label}.from must reference an existing node")
        if not isinstance(target, str) or target not in node_ids:
            errors.append(f"{label}.to must reference an existing node")
        if isinstance(source, str) and isinstance(target, str) and source == target:
            errors.append(f"{label} cannot connect a node to itself")
        if not isinstance(mode, str) or mode not in MODES:
            errors.append(f"{label}.mode is unsupported")
        refs_invalid = (
            not isinstance(refs, list)
            or not refs
            or any(not isinstance(ref, str) or not ref.strip() for ref in refs)
        )
        if isinstance(refs, list) and all(isinstance(ref, str) for ref in refs):
            refs_invalid = refs_invalid or len(refs) != len(set(refs))
        if refs_invalid:
            errors.append(f"{label}.allowed_refs must be a non-empty array of unique non-empty strings")
        if (
            isinstance(source, str) and source in node_ids
            and isinstance(target, str) and target in node_ids
            and source != target
        ):
            adjacency[source].add(target)
            incoming[target] += 1
            if isinstance(mode, str):
                ref_tuple = tuple(refs) if isinstance(refs, list) and all(isinstance(r, str) for r in refs) else ()
                key = (source, target, "", ())
                if key in edge_keys:
                    errors.append(f"duplicate edge: {source} -> {target}")
                edge_keys.add(key)

    if len(canonical) == 1:
        root = canonical[0]
        if incoming.get(root, 0):
            errors.append("canonical_source must not have incoming edges")
        reachable: set[str] = set()
        queue = deque([root])
        while queue:
            current = queue.popleft()
            if current in reachable:
                continue
            reachable.add(current)
            queue.extend(adjacency.get(current, set()) - reachable)
        unreachable = sorted(node_ids - reachable)
        if unreachable:
            errors.append(f"nodes are not reachable from canonical_source: {', '.join(unreachable)}")

    # Kahn's algorithm: any unprocessed node belongs to or depends on a cycle.
    indegree = dict(incoming)
    queue = deque(sorted(node_id for node_id, degree in indegree.items() if degree == 0))
    visited = 0
    while queue:
        current = queue.popleft()
        visited += 1
        for child in sorted(adjacency[current]):
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if visited != len(node_ids):
        errors.append("mirror-chain graph must be acyclic")
    return errors


def _unknown(value: dict[str, Any], allowed: set[str], label: str, errors: list[str]) -> None:
    for key in sorted(set(value) - allowed):
        errors.append(f"{label} contains unknown field: {key}")


def load_topology(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TopologyError(f"cannot read {path}: {exc}") from exc
    errors = validate_topology(data)
    if errors:
        raise TopologyError("; ".join(errors))
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--json", action="store_true", help="emit a machine-readable result")
    args = parser.parse_args()
    try:
        data = load_topology(args.manifest)
    except TopologyError as exc:
        result = {"valid": False, "status": "invalid", "errors": [str(exc)]}
        if args.json:
            print(json.dumps(result, sort_keys=True))
        else:
            print(f"amc-infrastructure: {exc}", file=sys.stderr)
        return 1
    result = {
        "valid": True,
        "status": "declaration_valid_not_live_verified",
        "node_count": len(data["nodes"]),
        "edge_count": len(data["edges"]),
        "provider_count": len({node["platform"] for node in data["nodes"]}),
        "live_state_verified": False,
        "writes_performed": False,
    }
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        print(
            "amc-infrastructure: valid declaration "
            f"({result['node_count']} nodes, {result['edge_count']} edges, "
            f"{result['provider_count']} providers); live state not verified"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
