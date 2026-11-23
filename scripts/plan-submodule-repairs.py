#!/usr/bin/env python3
"""Generate deterministic, non-mutating review plans from a remote inventory JSON report.

This tool never calls a network API, checks out source, initializes submodules, or
writes to repositories. It only reads an inventory JSON file and writes a plan.
Every finding is bound to the exact repository HEAD/tree and declaration/gitlink
evidence that was observed by the inventory scanner.
"""
from __future__ import annotations

import argparse
import configparser
import hashlib
import json
import sys
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlsplit, urlunsplit


def canonical_url(value: str) -> str:
    """Normalize transport/host only; preserve case-sensitive URL path data."""
    value = value.strip()
    if value.startswith("git@github.com:"):
        value = "https://github.com/" + value.split(":", 1)[1]
    elif value.startswith("ssh://git@github.com/"):
        value = "https://github.com/" + value.split("/", 3)[-1]
    parsed = urlsplit(value)
    if not parsed.scheme or not parsed.netloc:
        return value.rstrip("/").removesuffix(".git")
    scheme = parsed.scheme.casefold()
    host = (parsed.hostname or "").casefold()
    try:
        port = parsed.port
    except ValueError:
        return value
    if port and not ((scheme == "https" and port == 443) or (scheme == "http" and port == 80)):
        host = f"{host}:{port}"
    path = parsed.path.rstrip("/")
    if path.endswith(".git"):
        path = path[:-4]
    return urlunsplit((scheme, host, path, parsed.query, parsed.fragment))


def parse_declarations(content: str | None) -> tuple[list[dict[str, str]], list[str]]:
    if not content:
        return [], []
    parser = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
    parser.optionxform = str.lower
    try:
        parser.read_string(content)
    except configparser.Error as exc:
        return [], [f"invalid_gitmodules:{exc}"]
    declarations: list[dict[str, str]] = []
    errors: list[str] = []
    seen_paths: set[str] = set()
    for section in parser.sections():
        if not section.startswith('submodule "') or not section.endswith('"'):
            continue
        name = section[len('submodule "'):-1]
        path = parser.get(section, "path", fallback="").strip()
        url = parser.get(section, "url", fallback="").strip()
        if not path or not url:
            errors.append(f"declaration_missing_path_or_url:{name}")
            continue
        p = PurePosixPath(path)
        if p.is_absolute() or ".." in p.parts or path in {".", ""}:
            errors.append(f"unsafe_declaration_path:{path}")
            continue
        if path in seen_paths:
            errors.append(f"duplicate_declaration_path:{path}")
        seen_paths.add(path)
        declarations.append({"name": name, "path": path, "url": url})
    return sorted(declarations, key=lambda x: (x["path"], x["name"], x["url"])), sorted(errors)


def plan_repository(record: dict[str, Any]) -> dict[str, Any]:
    repository = record.get("repository")
    head, tree = record.get("head"), record.get("tree")
    status = record.get("status")
    gm = record.get("gitmodules") or {}
    links = record.get("gitlinks")
    evidence_complete = (
        status in {"complete", "warning"}
        and isinstance(repository, str) and bool(repository)
        and isinstance(head, str) and bool(head)
        and isinstance(tree, str) and bool(tree)
        and isinstance(links, list)
        and isinstance(gm, dict) and gm.get("error") is None
    )
    if not evidence_complete:
        return {
            "repository": repository,
            "status": "blocked",
            "reason": "Inventory evidence is incomplete or inaccessible; no repair suggestions generated.",
            "expected_old_state": {"head": head, "tree": tree, "gitmodules_blob_sha": gm.get("blob_sha")},
            "suggestions": [],
        }

    declarations, parse_errors = parse_declarations(gm.get("content"))
    if parse_errors:
        return {
            "repository": repository,
            "status": "blocked",
            "reason": "The .gitmodules evidence could not be parsed safely.",
            "parse_errors": parse_errors,
            "expected_old_state": {"head": head, "tree": tree, "gitmodules_blob_sha": gm.get("blob_sha")},
            "suggestions": [],
        }

    link_by_path: dict[str, str] = {}
    for link in links:
        if not isinstance(link, dict) or not isinstance(link.get("path"), str) or not isinstance(link.get("commit"), str):
            return {
                "repository": repository, "status": "blocked",
                "reason": "Malformed gitlink evidence; no suggestions generated.",
                "expected_old_state": {"head": head, "tree": tree, "gitmodules_blob_sha": gm.get("blob_sha")},
                "suggestions": [],
            }
        if link["path"] in link_by_path:
            return {
                "repository": repository, "status": "blocked",
                "reason": "Duplicate gitlink paths; no suggestions generated.",
                "expected_old_state": {"head": head, "tree": tree, "gitmodules_blob_sha": gm.get("blob_sha")},
                "suggestions": [],
            }
        link_by_path[link["path"]] = link["commit"]

    decl_by_path: dict[str, dict[str, str]] = {}
    for declaration in declarations:
        if declaration["path"] in decl_by_path:
            return {
                "repository": repository, "status": "blocked",
                "reason": "Duplicate declaration paths; no suggestions generated.",
                "expected_old_state": {"head": head, "tree": tree, "gitmodules_blob_sha": gm.get("blob_sha")},
                "suggestions": [],
            }
        decl_by_path[declaration["path"]] = declaration

    suggestions: list[dict[str, Any]] = []
    for path in sorted(set(decl_by_path) | set(link_by_path)):
        declaration = decl_by_path.get(path)
        gitlink_sha = link_by_path.get(path)
        if declaration and not gitlink_sha:
            code = "declaration_without_gitlink"
            rationale = "A .gitmodules declaration exists but the committed tree has no mode-160000 gitlink."
        elif gitlink_sha and not declaration:
            code = "gitlink_without_declaration"
            rationale = "A mode-160000 gitlink exists but no matching .gitmodules declaration was found."
        else:
            continue
        suggestions.append({
            "code": code,
            "path": path,
            "review_action": "human_review_required",
            "rationale": rationale,
            "observed_declaration": declaration,
            "observed_gitlink_sha": gitlink_sha,
            "proposed_mutation": None,
        })

    # URL mismatches are not inferred from a gitlink: Git tree entries carry no URL.
    # This generator intentionally does not guess repository identity or desired pins.
    status_out = "review_required" if suggestions else "no_structural_drift_detected"
    return {
        "repository": repository,
        "status": status_out,
        "expected_old_state": {
            "head": head,
            "tree": tree,
            "gitmodules_blob_sha": gm.get("blob_sha"),
            "gitlink_paths_and_shas": [{"path": p, "commit": link_by_path[p]} for p in sorted(link_by_path)],
        },
        "suggestions": suggestions,
        "safety": {
            "review_only": True,
            "proposed_mutation_is_null": True,
            "no_repository_writes": True,
            "no_submodule_init_or_fetch": True,
            "no_pin_or_directory_changes": True,
            "no_authorization_granted": True,
        },
    }


def build_plan(report: dict[str, Any]) -> dict[str, Any]:
    if report.get("read_only") is not True or not isinstance(report.get("repositories"), list):
        raise ValueError("Input must be a read-only registered-consumer inventory report")
    plans = [plan_repository(x) for x in report["repositories"] if isinstance(x, dict)]
    plans.sort(key=lambda x: str(x.get("repository", "")))
    identity = {
        "inventory_schema_version": report.get("schema_version"),
        "registry": report.get("registry"),
        "repositories": [{
            "repository": x.get("repository"),
            "head": x.get("expected_old_state", {}).get("head"),
            "tree": x.get("expected_old_state", {}).get("tree"),
            "status": x.get("status"),
            "suggestions": x.get("suggestions", []),
        } for x in plans],
    }
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {
        "schema_version": 1,
        "plan_id": "sha256:" + digest,
        "source_inventory_generated_at": report.get("generated_at"),
        "source_registry": report.get("registry"),
        "read_only": True,
        "plan_only": True,
        "repository_count": len(plans),
        "review_required": sum(1 for x in plans if x["status"] in {"review_required", "blocked"}),
        "suggestion_count": sum(len(x.get("suggestions", [])) for x in plans),
        "repositories": plans,
        "safety": {
            "no_network_access": True,
            "no_repository_writes": True,
            "no_submodule_initialization_or_fetch": True,
            "no_source_execution": True,
            "no_authorization_or_mutation": True,
            "revalidate_expected_old_state_before_any_future_action": True,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, help="Read-only inventory JSON input")
    parser.add_argument("--json-out", required=True)
    parser.add_argument("--markdown-out", required=True)
    args = parser.parse_args()
    try:
        with open(args.inventory, encoding="utf-8") as stream:
            report = json.load(stream)
        plan = build_plan(report)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"plan generation failed: {exc}", file=sys.stderr)
        return 2
    with open(args.json_out, "w", encoding="utf-8") as stream:
        json.dump(plan, stream, indent=2, sort_keys=True)
        stream.write("\n")
    lines = [
        "# Deterministic submodule repair review plan", "",
        f"- Plan ID: `{plan['plan_id']}`",
        f"- Source inventory: {plan.get('source_inventory_generated_at') or 'unknown'}",
        f"- Repositories: {plan['repository_count']}",
        f"- Review required: {plan['review_required']}",
        f"- Suggestions: {plan['suggestion_count']}",
        "- Mutations: none", "",
        "## Repository results", "",
        "| Repository | Status | Suggestions | Expected HEAD |",
        "|---|---|---:|---|",
    ]
    for item in plan["repositories"]:
        old = item.get("expected_old_state", {})
        lines.append(f"| {item.get('repository', 'unknown')} | {item['status']} | {len(item.get('suggestions', []))} | {old.get('head') or '—'} |")
    lines += ["", "## Review suggestions", ""]
    for item in plan["repositories"]:
        for suggestion in item.get("suggestions", []):
            lines.append(f"- **{item['repository']}** `{suggestion['code']}` at `{suggestion['path']}`: {suggestion['rationale']}")
    if plan["suggestion_count"] == 0:
        lines.append("- No declaration/gitlink structural drift detected in complete evidence.")
    lines += ["", "## Safety", "",
              "This artifact is a review aid, not an execution plan. It contains no proposed mutations.",
              "It grants no authorization and performs no network access, repository writes, source execution,",
              "submodule initialization/fetch, pin updates, directory changes, or mirror propagation.",
              "Any future action must revalidate the exact expected HEAD, tree, .gitmodules blob, and gitlink state",
              "and pass through the common authorization and review lifecycle."]
    with open(args.markdown_out, "w", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")
    print(json.dumps({"plan_id": plan["plan_id"], "review_required": plan["review_required"],
                      "suggestion_count": plan["suggestion_count"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
