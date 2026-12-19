#!/usr/bin/env python3
"""Deterministic offline workflow source assembler; never executes workflows or calls providers."""
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, sys
from pathlib import Path, PurePosixPath
from typing import Any

SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
USES_RE = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?([^\s'\"#]+)", re.MULTILINE)
SUFFIXES = {".yml", ".yaml"}

class AssemblyError(ValueError):
    pass

def canonical_json(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()

def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def safe_relative(value: str) -> str:
    p = PurePosixPath(value)
    if p.is_absolute() or not p.parts or any(part in {"", ".", ".."} for part in p.parts):
        raise AssemblyError(f"unsafe repository path: {value!r}")
    return p.as_posix()

def load_manifest(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AssemblyError(f"cannot read valid manifest: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != 1 or data.get("engine_id") != "agnostic-full-pipeline-assembly":
        raise AssemblyError("unsupported or malformed manifest identity")
    safety = data.get("safety")
    forbidden = ("network","workflow_dispatch","provider_writes","branch_push","pull_request_creation","merge","mirror_propagation")
    if not isinstance(safety, dict) or safety.get("default_mode") != "offline-dry-run":
        raise AssemblyError("manifest safety contract missing")
    if any(safety.get(key) is not False for key in forbidden):
        raise AssemblyError("manifest attempts to enable an excluded operation")
    if safety.get("authorization_authority") != "FSA Global Authorization Gate #1011":
        raise AssemblyError("manifest must retain #1011 as sole authorization authority")
    groups = data.get("groups")
    if not isinstance(groups, list) or not groups:
        raise AssemblyError("manifest must declare groups")
    ids = set()
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("id"), str) or group["id"] in ids:
            raise AssemblyError("malformed or duplicate group")
        ids.add(group["id"])
        if not isinstance(group.get("include_all"), bool) or not isinstance(group.get("members"), list):
            raise AssemblyError(f"malformed members for group {group['id']}")
        for member in group["members"]:
            safe_relative(member)
    return data

def discover_workflows(root: Path, workflow_root: str) -> tuple[list[str], list[str]]:
    base = root / safe_relative(workflow_root)
    if not base.is_dir() or base.is_symlink():
        raise AssemblyError(f"workflow root unavailable or unsafe: {workflow_root}")
    found, errors = [], []
    for current, dirs, names in os.walk(base, followlinks=False):
        here = Path(current)
        symlink_dirs = [d for d in dirs if (here / d).is_symlink()]
        errors.extend(f"workflow directory is a symlink and was not scanned: {(here / d).relative_to(root).as_posix()}" for d in symlink_dirs)
        dirs[:] = sorted(d for d in dirs if d not in symlink_dirs)
        for name in sorted(names):
            path = here / name
            if path.suffix.lower() not in SUFFIXES:
                continue
            rel = path.relative_to(root).as_posix()
            if path.is_symlink() or not path.is_file():
                errors.append(f"workflow source is not a regular file: {rel}")
            else:
                found.append(rel)
    return sorted(found), errors

def inspect_source(root: Path, rel: str) -> dict[str, Any]:
    path = root / safe_relative(rel)
    if path.is_symlink() or not path.is_file():
        raise AssemblyError(f"workflow source disappeared or is unsafe: {rel}")
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AssemblyError(f"workflow is not UTF-8: {rel}") from exc
    local, external = [], []
    for ref in sorted(set(USES_RE.findall(text))):
        if ref.startswith("./.github/workflows/"):
            local.append(safe_relative(ref[2:]))
        elif "@" in ref:
            name, revision = ref.rsplit("@", 1)
            external.append({"reference":ref,"revision":revision,
                "kind":"reusable-workflow" if ".github/workflows/" in name else "action-or-container",
                "immutable":bool(SHA_RE.fullmatch(revision))})
        else:
            external.append({"reference":ref,"revision":"","kind":"unresolved","immutable":False})
    return {"path":rel,"sha256":digest(raw),"size_bytes":len(raw),
            "local_workflow_dependencies":sorted(set(local)),"external_dependencies":external}

def resolve_closure(selected: list[str], inventory: dict[str, dict[str, Any]]) -> tuple[list[str], list[str]]:
    closure, blockers, pending = set(), [], list(selected)
    while pending:
        current = pending.pop()
        if current in closure:
            continue
        if current not in inventory:
            blockers.append(f"missing local reusable workflow dependency: {current}")
            continue
        closure.add(current)
        pending.extend(inventory[current]["local_workflow_dependencies"])
    return sorted(closure), sorted(set(blockers))

def assemble(root: Path, manifest_path: Path, group_id: str | None, source_revision: str, output_dir: Path, workflow_path: str | None = None) -> dict[str, Any]:
    if not SHA_RE.fullmatch(source_revision):
        raise AssemblyError("source_revision must be a full 40-character commit SHA")
    manifest = load_manifest(manifest_path)
    paths, scan_errors = discover_workflows(root, manifest["workflow_root"])
    inventory = {p:inspect_source(root,p) for p in paths}
    groups = {g["id"]:g for g in manifest["groups"]}
    if bool(group_id) == bool(workflow_path):
        raise AssemblyError("select exactly one workflow group or individual workflow")
    if workflow_path:
        selected_path = safe_relative(workflow_path)
        group_id = "workflow-" + Path(selected_path).stem
        group = {"id":group_id,"description":f"Single workflow source: {selected_path}","include_all":False,"members":[selected_path]}
    else:
        if group_id not in groups:
            raise AssemblyError(f"unknown workflow group: {group_id}")
        group = groups[group_id]
    members = paths if group["include_all"] else sorted(set(group["members"]))
    blockers = list(scan_errors)
    blockers.extend(f"declared group member not found in inventory: {m}" for m in members if m not in inventory)
    closure, missing = resolve_closure(members, inventory)
    blockers.extend(missing)
    external = []
    for rel in closure:
        for dep in inventory[rel]["external_dependencies"]:
            external.append({"source":rel,**dep})
            if manifest.get("require_immutable_external_uses", True) and not dep["immutable"]:
                blockers.append(f"mutable or unresolved external dependency in {rel}: {dep['reference']}")
    blockers = sorted(set(blockers))
    branch_kind = "workflow" if workflow_path else "group"
    branch_name = f"assembly/{branch_kind}/{group_id}-{source_revision[:12]}"
    core = {
      "schema_version":1,"engine_id":manifest["engine_id"],
      "assembly_id":f"{group_id}-{source_revision[:12]}",
      "assembly_branch":{"name":branch_name,"base_ref":"main","status":"planned" if not blockers else "blocked",
        "created":False,"pushed":False,"merge_requested":False,"merge_authorized":False},
      "group":{"id":group_id,"description":group["description"]},
      "source_revision":source_revision,"workflow_root":manifest["workflow_root"],
      "inventory_complete":not scan_errors,"inventory_count":len(paths),
      "group_member_count":len(members),"dependency_closure_count":len(closure),
      "source_files":[inventory[p] for p in closure],
      "external_dependencies":sorted(external,key=lambda x:(x["source"],x["reference"])),
      "blockers":blockers,"status":"verified" if not blockers else "blocked",
      "execution":{"mode":"offline-dry-run","workflow_content_executed":False,
        "network_accessed":False,"provider_mutations":False,"git_refs_changed":False,
        "branch_pushed":False,"pull_request_created":False,"merged":False,"mirror_propagation":False}
    }
    assembly_hash = digest(canonical_json(core))
    result = {**core,"assembly_sha256":assembly_hash}
    bundle = output_dir / f"assembly-{group_id}-{assembly_hash[:12]}"
    if bundle.exists():
        shutil.rmtree(bundle)
    for rel in closure:
        dest = bundle / "sources" / rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(root / rel,dest)
    bundle.mkdir(parents=True,exist_ok=True)
    (bundle / "assembly.json").write_bytes(canonical_json(result))
    return {"result":result,"bundle":str(bundle)}

def main(argv: list[str] | None = None) -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root",type=Path,default=Path("."))
    parser.add_argument("--manifest",type=Path,default=Path("config/full-pipeline-assembly.json"))
    selection=parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--group")
    selection.add_argument("--workflow")
    parser.add_argument("--source-revision",required=True)
    parser.add_argument("--output-dir",type=Path,default=Path("assembly-output"))
    args=parser.parse_args(argv)
    try:
        result=assemble(args.source_root.resolve(),args.manifest.resolve(),args.group,args.source_revision,args.output_dir.resolve(),workflow_path=args.workflow)
    except (AssemblyError,OSError) as exc:
        print(json.dumps({"status":"error","error":str(exc)},sort_keys=True),file=sys.stderr)
        return 2
    print(json.dumps(result,indent=2,sort_keys=True))
    return 0 if result["result"]["status"]=="verified" else 2

if __name__=="__main__":
    raise SystemExit(main())
