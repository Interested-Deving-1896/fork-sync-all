#!/usr/bin/env python3
"""Reconcile source inventory and execution metadata without conflating declarations with observations."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


class ReconcileError(ValueError):
    pass


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReconcileError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ReconcileError(f"input must be a JSON object: {path}")
    return value


def stable_id(kind: str, *parts: Any) -> str:
    raw = json.dumps([kind, *parts], sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return f"{kind}:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:24]}"


def reconcile(source_inputs: list[dict[str, Any]], github_inputs: list[dict[str, Any]],
              gitlab_inputs: list[dict[str, Any]],
              forge_inputs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[str, dict[str, Any]] = {}
    coverage: list[dict[str, Any]] = []
    warnings: list[str] = []

    def add_node(node: dict[str, Any]) -> str:
        nodes.setdefault(node["id"], node)
        return node["id"]

    def add_edge(kind: str, source: str, target: str, evidence: str, **extra: Any) -> None:
        edge_id = stable_id("edge", kind, source, target, evidence, extra)
        edges.setdefault(edge_id, {"id": edge_id, "kind": kind, "source": source,
                                   "target": target, "evidence": evidence, **extra})

    source_index: dict[tuple[str, str], dict[str, Any]] = {}
    asset_ids_by_repo_path: dict[tuple[str, str, str], str] = {}
    pending_static_edges: list[tuple[str, str, dict[str, Any]]] = []
    for report in source_inputs:
        provider = report.get("provider")
        namespace = report.get("namespace")
        if not isinstance(provider, str) or not isinstance(namespace, str):
            raise ReconcileError("source inventory requires provider and namespace")
        coverage.append({"kind": "source-inventory", "provider": provider,
                         "namespace": namespace, "coverage": report.get("coverage", "unknown"),
                         "scope": report.get("scope", {})})
        if report.get("coverage") != "complete-for-visible-repositories":
            warnings.append(f"{provider}:{namespace} source inventory is partial or unverified")
        for failure in report.get("failures", []):
            warnings.append(f"{provider}:{failure.get('repository', 'unknown')} inaccessible or unverified")
        for repository in report.get("repositories", []):
            repo_name = repository.get("repository")
            revision = repository.get("revision")
            if not isinstance(repo_name, str) or not isinstance(revision, str):
                warnings.append(f"{provider}: repository record missing name or pinned revision")
                continue
            repo_id = add_node({"id": stable_id("repository", provider, repo_name),
                                "type": "repository", "provider": provider,
                                "repository": repo_name})
            source_index[(provider, repo_name)] = repository
            for asset in repository.get("automation_paths", []):
                path = asset.get("path")
                if not isinstance(path, str):
                    continue
                asset_id = add_node({"id": stable_id("asset", provider, repo_name, revision, path,
                                                      asset.get("object_id")),
                                     "type": "automation-asset", "provider": provider,
                                     "repository": repo_name, "path": path,
                                     "repository_revision": revision,
                                     "object_id": asset.get("object_id"),
                                     "provenance": "unknown-or-unverified"})
                asset_ids_by_repo_path[(provider, repo_name, path)] = asset_id
                add_edge("asset-present-in-repository", asset_id, repo_id,
                         "pinned-source-inventory", revision=revision)
            for ref in repository.get("consumer_edges", []):
                consumer_path = ref.get("consumer_path")
                if not isinstance(consumer_path, str):
                    continue
                consumer_id = asset_ids_by_repo_path.get((provider, repo_name, consumer_path))
                if consumer_id is None:
                    consumer_id = add_node({"id": stable_id("reference-source", provider, repo_name,
                                                             revision, consumer_path),
                                             "type": "automation-reference", "provider": provider,
                                             "repository": repo_name, "path": consumer_path,
                                             "repository_revision": revision,
                                             "provenance": "unknown-or-unverified"})
                pending_static_edges.append((provider, repo_name, {**ref, "_consumer_id": consumer_id}))

    for provider, repo_name, ref in pending_static_edges:
        target_repo = ref.get("target_repository") or repo_name
        target_path = ref.get("target_path")
        target_id = asset_ids_by_repo_path.get((provider, target_repo, target_path)) if target_path else None
        if target_id is None:
            target_id = add_node({"id": stable_id("unresolved-reference", provider, repo_name,
                                                  ref.get("target")),
                                  "type": "automation-reference", "provider": provider,
                                  "repository": target_repo, "path": target_path,
                                  "provenance": "unknown-or-unverified"})
        add_edge("declared-static-consumer", ref["_consumer_id"], target_id,
                 "source-reference", resolution=ref.get("resolution", "unknown"),
                 reference=ref.get("reference"), declared_target=ref.get("target"))

    observed_count = 0
    for provider, reports, collection_key in (
        ("github", github_inputs, "runs"),
        ("gitlab", gitlab_inputs, "pipelines"),
        ("gitea", forge_inputs or [], "runs"),
        ("forgejo", forge_inputs or [], "runs"),
        ("codeberg", forge_inputs or [], "runs"),
    ):
        for report in reports:
            if provider in {"gitea", "forgejo", "codeberg"} and report.get("provider") != provider:
                continue
            namespace = report.get("namespace", "unknown")
            coverage.append({"kind": "execution-evidence", "provider": provider,
                             "namespace": namespace, "coverage": report.get("coverage", "unknown"),
                             "scope": report.get("scope", {})})
            if report.get("coverage") != "complete-for-visible-repositories":
                warnings.append(f"{provider}:{namespace} execution evidence is partial or unverified")
            for failure in report.get("failures", []):
                warnings.append(f"{provider}:{failure.get('repository', 'unknown')} execution evidence inaccessible")
            for repository in report.get("repositories", []):
                repo_name = repository.get("repository")
                if not isinstance(repo_name, str):
                    continue
                repo_id = stable_id("repository", provider, repo_name)
                if repo_id not in nodes:
                    repo_id = add_node({"id": repo_id, "type": "repository",
                                        "provider": provider, "repository": repo_name})
                for execution in repository.get(collection_key, []):
                    execution_id_value = execution.get("id")
                    revision = execution.get("head_sha") if provider in {"github", "gitea", "forgejo", "codeberg"} else execution.get("sha")
                    execution_id = add_node({
                        "id": stable_id("execution", provider, repo_name, execution_id_value,
                                        execution.get("run_attempt", 1)),
                        "type": "observed-execution", "provider": provider,
                        "repository": repo_name, "execution_id": execution_id_value,
                        "revision": revision, "status": execution.get("status"),
                        "conclusion": execution.get("conclusion") if provider == "github"
                                      else execution.get("status"),
                        "workflow_path": execution.get("path") if provider == "github" else None,
                    })
                    observed_count += 1
                    add_edge("observed-execution-for-repository", execution_id, repo_id,
                             "provider-run-metadata")
                    source_repo = source_index.get((provider, repo_name))
                    if not source_repo or not isinstance(revision, str):
                        continue
                    if source_repo.get("revision") != revision:
                        continue
                    if provider in {"github", "gitea", "forgejo", "codeberg"}:
                        workflow_path = execution.get("path")
                        if not isinstance(workflow_path, str):
                            continue
                        match = next((a for a in source_repo.get("automation_paths", [])
                                      if a.get("path") == workflow_path), None)
                        if match:
                            asset_id = stable_id("asset", provider, repo_name, revision,
                                                 workflow_path, match.get("object_id"))
                            if asset_id in nodes:
                                add_edge("observed-execution-matches-asset", execution_id, asset_id,
                                         "exact-repository-revision-and-workflow-path")
    return {
        "schema_version": "1.0",
        "graph_kind": "automation-source-and-execution-observation-graph",
        "coverage": "partial" if warnings or any(c.get("coverage") != "complete-for-visible-repositories"
                                                   for c in coverage) else "complete-for-supplied-inputs",
        "nodes": sorted(nodes.values(), key=lambda item: item["id"]),
        "edges": sorted(edges.values(), key=lambda item: item["id"]),
        "coverage_records": coverage,
        "summary": {"node_count": len(nodes), "edge_count": len(edges),
                    "observed_execution_count": observed_count},
        "warnings": sorted(set(warnings)),
        "semantics": {
            "static_edges_are_declarations_not_execution": True,
            "execution_records_are_provider_observations_not_attestations": True,
            "provenance_defaults_to_unknown_or_unverified": True,
            "asset_execution_link_requires_exact_revision_and_path": True,
            "secret_values_collected": False,
            "provider_writes_performed": False
        }
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-inventory", action="append", type=Path, default=[])
    parser.add_argument("--github-run-evidence", action="append", type=Path, default=[])
    parser.add_argument("--gitlab-run-evidence", action="append", type=Path, default=[])
    parser.add_argument("--forge-run-evidence", action="append", type=Path, default=[],
                        help="Gitea, Forgejo, or Codeberg Actions evidence JSON")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = reconcile([load_json(p) for p in args.source_inventory],
                           [load_json(p) for p in args.github_run_evidence],
                           [load_json(p) for p in args.gitlab_run_evidence],
                           [load_json(p) for p in args.forge_run_evidence])
    except ReconcileError as exc:
        print(f"Automation evidence reconciliation failed: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 1 if result["coverage"] == "partial" else 0


if __name__ == "__main__":
    raise SystemExit(main())
