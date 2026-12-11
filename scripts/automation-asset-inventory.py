#!/usr/bin/env python3
"""Read-only inventory of local GitHub Actions and GitLab CI assets."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any
import yaml

VERSION = "1.0"
SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache"}
YAML_SUFFIXES = {".yml", ".yaml"}
SECRET = re.compile(r"\$\{\{\s*secrets\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
VARIABLE = re.compile(r"\$\{\{\s*vars\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
ENV = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")
SHA = re.compile(r"^[0-9a-fA-F]{40}$")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def asset_id(path: str, checksum: str) -> str:
    return "fsa-asset:" + hashlib.sha256(f"{path}\0{checksum}".encode()).hexdigest()[:24]


def files(root: Path):
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink() and not any(p in SKIP for p in path.relative_to(root).parts):
            yield path


def read_yaml(path: Path, warnings: list, label: str) -> Any:
    try:
        with path.open(encoding="utf-8") as stream:
            return yaml.safe_load(stream) or {}
    except (OSError, UnicodeError, yaml.YAMLError):
        warnings.append({"path": label, "code": "yaml_parse_error",
                         "message": "YAML parsing failed; source text omitted to avoid exposing embedded values."})
        return {}


def gh_kind(ref: str, job: bool = False) -> str:
    if ref.startswith("./"):
        return "local_reusable_workflow" if job or ".github/workflows/" in ref else "local_action"
    if ref.startswith("docker://"):
        return "container_action"
    if ref.lower().endswith((".yml", ".yaml")) or ".github/workflows/" in ref:
        return "reusable_workflow"
    return "action_reference"


def split_ref(ref: str):
    if ref.startswith(("./", "docker://")) or "@" not in ref:
        return ref, None
    target, revision = ref.rsplit("@", 1)
    return target, revision or None


def github_edges(doc: Any, path: str):
    edges = []
    jobs = doc.get("jobs", {}) if isinstance(doc, dict) else {}
    if not isinstance(jobs, dict):
        return edges
    for job_id, job in jobs.items():
        if not isinstance(job, dict):
            continue
        refs = [(job.get("uses"), str(job_id), True)]
        steps = job.get("steps", [])
        if isinstance(steps, list):
            refs.extend((step.get("uses"), f"{job_id}.steps[{i}]", False)
                        for i, step in enumerate(steps) if isinstance(step, dict))
        for ref, unit, is_job in refs:
            if not isinstance(ref, str):
                continue
            target, revision = split_ref(ref)
            edges.append({"consumer_path": path, "consumer_unit": unit,
                          "relationship": gh_kind(ref, is_job), "reference": ref,
                          "target": target, "revision": revision,
                          "revision_immutable": bool(revision and SHA.fullmatch(revision))})
    return edges


def gitlab_edges(doc: Any, path: str):
    if not isinstance(doc, dict):
        return []
    raw = doc.get("include") or []
    entries = raw if isinstance(raw, list) else [raw]
    edges = []
    for i, entry in enumerate(entries):
        if isinstance(entry, str):
            target, details = entry, {"kind": "include_reference"}
        elif isinstance(entry, dict):
            details = {k: v for k, v in entry.items()
                       if k in {"local", "project", "remote", "template", "component", "ref", "file"}
                       and isinstance(v, (str, int, float, bool, type(None)))}
            target = next((str(entry[k]) for k in ("local", "project", "remote", "template", "component")
                           if isinstance(entry.get(k), str)), "")
        else:
            continue
        if target:
            revision = details.get("ref")
            edges.append({"consumer_path": path, "consumer_unit": f"include[{i}]",
                          "relationship": "gitlab_pipeline_include", "reference": target,
                          "target": target, "revision": revision,
                          "revision_immutable": bool(revision and SHA.fullmatch(str(revision))),
                          "include_metadata": details})
    return edges


def local_path(root: Path, target: str):
    if not target.startswith(("./", "/")):
        return None
    candidate = (root / target.lstrip("/")).resolve()
    try:
        return candidate.relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


def config_refs(path: Path):
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        source = ""
    secrets = sorted(set(SECRET.findall(source)))
    variables = sorted(set(VARIABLE.findall(source)))
    unknown = sorted({a or b for a, b in ENV.findall(source) if (a or b) not in secrets + variables}) if path.name == ".gitlab-ci.yml" else []
    return {"variables": variables, "secret_refs": secrets, "unclassified_environment_refs": unknown}


def build_inventory(root: Path):
    root = root.resolve()
    warnings, candidates = [], []
    for path in files(root):
        rel, name, parts = path.relative_to(root).as_posix(), path.name.lower(), path.parts
        if len(parts) >= 3 and parts[-3:-1] == (".github", "workflows") and path.suffix.lower() in YAML_SUFFIXES:
            candidates.append((path, "github_workflow", "github_actions"))
        elif rel == ".gitlab-ci.yml":
            candidates.append((path, "gitlab_pipeline", "gitlab_ci"))
        elif name in {"action.yml", "action.yaml"}:
            candidates.append((path, "action_implementation", "github_actions"))
        elif len(parts) >= 3 and parts[-3:-1] == (".github", "workflow-templates") and path.suffix.lower() in YAML_SUFFIXES:
            candidates.append((path, "workflow_template", "github_actions"))

    # Local GitLab include files are reusable pipeline components.
    gitlab = root / ".gitlab-ci.yml"
    if gitlab.is_file():
        doc = read_yaml(gitlab, warnings, ".gitlab-ci.yml")
        for edge in gitlab_edges(doc, ".gitlab-ci.yml"):
            local = edge.get("include_metadata", {}).get("local")
            rel = local_path(root, local) if isinstance(local, str) else None
            target = root / rel if rel else None
            if target and target.is_file() and target.suffix.lower() in YAML_SUFFIXES:
                candidates.append((target, "pipeline_component", "gitlab_ci"))
    candidates = list({p.relative_to(root).as_posix(): (p, k, v) for p, k, v in candidates}.values())

    assets, parsed, path_ids = [], {}, {}
    for path, kind, provider in sorted(candidates, key=lambda item: item[0].as_posix()):
        rel, checksum = path.relative_to(root).as_posix(), digest(path)
        doc = read_yaml(path, warnings, rel)
        aid = asset_id(rel, checksum)
        item = {"asset_id": aid, "asset_kind": kind, "provider": provider, "path": rel,
                "content_digest": f"sha256:{checksum}", "source_revision": None,
                "origin": {"classification": "unknown-or-unverified", "confidence": "unknown",
                           "evidence": ["Local file presence does not prove authorship, import history, or generator lineage."]},
                "configuration_references": config_refs(path)}
        if kind == "action_implementation" and isinstance(doc, dict):
            runs = doc.get("runs") if isinstance(doc.get("runs"), dict) else {}
            inputs, outputs = doc.get("inputs", {}), doc.get("outputs", {})
            item["action_metadata"] = {"name": doc.get("name"),
                "input_names": sorted(inputs) if isinstance(inputs, dict) else [],
                "output_names": sorted(outputs) if isinstance(outputs, dict) else [],
                "runs_using": runs.get("using"), "runs_main": runs.get("main"), "runs_image": runs.get("image")}
        if kind in {"github_workflow", "workflow_template"} and isinstance(doc, dict):
            jobs = doc.get("jobs") if isinstance(doc.get("jobs"), dict) else {}
            item["workflow_metadata"] = {"name": doc.get("name"), "permissions": doc.get("permissions"),
                                          "concurrency": doc.get("concurrency"), "job_ids": sorted(map(str, jobs))}
        if kind in {"gitlab_pipeline", "pipeline_component"} and isinstance(doc, dict):
            item["pipeline_metadata"] = {"stages": doc.get("stages", []),
                "job_names": sorted(str(k) for k, v in doc.items() if isinstance(v, dict)
                                     and k not in {"default", "workflow", "include", "variables", "stages"})}
        assets.append(item); parsed[rel] = doc; path_ids[rel] = aid

    edges = []
    for rel, doc in parsed.items():
        item = next(a for a in assets if a["path"] == rel)
        if item["asset_kind"] in {"github_workflow", "workflow_template"}:
            found = github_edges(doc, rel)
        elif item["asset_kind"] == "action_implementation":
            runs = doc.get("runs", {}) if isinstance(doc, dict) else {}
            found = github_edges({"jobs": {"action": {"steps": runs.get("steps", [])}}}, rel) if isinstance(runs, dict) else []
        else:
            found = gitlab_edges(doc, rel)
        for edge in found:
            local = local_path(root, edge["target"])
            resolved = path_ids.get(local or "")
            if local and not resolved and (root / local).is_dir():
                resolved = path_ids.get(f"{local}/action.yml") or path_ids.get(f"{local}/action.yaml")
            edge.update({"target_asset_id": resolved,
                         "resolution": "resolved-local" if resolved else ("local-unresolved" if local else "external-or-provider-native"),
                         "consumer_asset_id": item["asset_id"]})
            edges.append(edge)
    assets.sort(key=lambda a: (a["path"], a["asset_id"]))
    edges.sort(key=lambda e: (e["consumer_path"], e["consumer_unit"], e["reference"]))
    return {"schema_version": VERSION, "inventory_scope": "checked-in-local-files-only",
            "repository": {"identity": "local-worktree", "revision": None},
            "coverage": {"complete_for_scanned_local_paths": True, "remote_provider_inventory": "not-performed",
                         "marketplace_inventory": "not-performed", "observed_execution_inventory": "not-performed",
                         "source_revision_evidence": "unavailable", "asset_count": len(assets),
                         "consumer_reference_count": len(edges)},
            "assets": assets, "consumer_edges": edges, "warnings": warnings,
            "safety": {"read_only": True, "remote_requests": False, "automation_executed": False,
                       "provider_writes": False, "secret_values_collected": False}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    report = build_inventory(args.root)
    output = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 1 if report["warnings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
