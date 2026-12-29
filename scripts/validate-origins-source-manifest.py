#!/usr/bin/env python3
"""Validate the read-only FSA Origins source inventory."""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path
from urllib.parse import urlparse
try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError as exc:
    print(f"validate-origins-source-manifest: missing jsonschema dependency: {exc}", file=sys.stderr)
    raise SystemExit(2)
ROOT=Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST=ROOT/"config/origins-source-manifest.json"
DEFAULT_SCHEMA=ROOT/"schemas/origins-source-manifest.schema.json"
SHA_RE=re.compile(r"^[0-9a-f]{40}$")
def validate(manifest_path: Path, schema_path: Path) -> list[str]:
    try: manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError: return [f"manifest not found: {manifest_path}"]
    except (OSError,json.JSONDecodeError) as exc: return [f"manifest is not readable valid JSON: {exc}"]
    try: schema=json.loads(schema_path.read_text(encoding="utf-8"))
    except FileNotFoundError: return [f"schema not found: {schema_path}"]
    except (OSError,json.JSONDecodeError) as exc: return [f"schema is not readable valid JSON: {exc}"]
    try: Draft202012Validator.check_schema(schema)
    except Exception as exc: return [f"schema is invalid: {exc}"]
    errors=[]
    for error in sorted(Draft202012Validator(schema,format_checker=FormatChecker()).iter_errors(manifest),key=lambda item:list(map(str,item.path))):
        location=".".join(str(part) for part in error.absolute_path) or "<root>"
        errors.append(f"{location}: {error.message}")
    if errors: return errors
    inventory=manifest["inventory_source"]
    if not SHA_RE.fullmatch(inventory["tree_sha"]): errors.append("inventory_source.tree_sha must be an immutable 40-character Git SHA")
    seen_ids=set(); seen_paths=set()
    for index,source in enumerate(manifest["sources"]):
        prefix=f"sources[{index}]"; source_id=source["source_id"]; path=source["submodule_path"]
        if source_id in seen_ids: errors.append(f"{prefix}: duplicate source_id {source_id!r}")
        seen_ids.add(source_id)
        if path in seen_paths: errors.append(f"{prefix}: duplicate submodule_path {path!r}")
        seen_paths.add(path)
        parsed=urlparse(source["canonical_upstream_url"])
        if parsed.hostname!=source["source_host"]: errors.append(f"{prefix}: source_host does not match canonical_upstream_url")
        if parsed.username or parsed.password or parsed.query or parsed.fragment: errors.append(f"{prefix}: canonical_upstream_url must not contain credentials, query, or fragment")
        if source["pinned_revision"]!=source["evidence"]["gitlink_sha"]: errors.append(f"{prefix}: pinned_revision must equal the evidenced gitlink_sha")
        if source["evidence"]["commit"]!=inventory["commit"]: errors.append(f"{prefix}: evidence commit must equal inventory_source.commit")
        if source["evidence"]["blob_sha"]!=inventory["gitmodules_blob_sha"]: errors.append(f"{prefix}: evidence blob_sha must equal inventory_source.gitmodules_blob_sha")
        if source["lifecycle"] in {"validated","accepted"}:
            if not source["adapter_path"] or not source["license_spdx"]: errors.append(f"{prefix}: validated/accepted sources require adapter_path and license_spdx")
            if not source["supported_platforms"] or not source["supported_architectures"]: errors.append(f"{prefix}: validated/accepted sources require platform and architecture evidence")
        value=source["adapter_path"]
        if value is not None and (value.startswith("/") or ".." in Path(value).parts or "\\" in value):
            errors.append(f"{prefix}: adapter_path must be a safe repository-relative path")
        if source["working_repository_url"] is None and source["mirror_destinations"]:
            errors.append(f"{prefix}: mirror destinations require a separately evidenced working repository")
    return errors
def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",nargs="?",type=Path,default=DEFAULT_MANIFEST)
    parser.add_argument("--schema",type=Path,default=DEFAULT_SCHEMA)
    args=parser.parse_args(); errors=validate(args.manifest,args.schema)
    if errors:
        print(f"validate-origins-source-manifest: {len(errors)} error(s)")
        for error in errors: print(f"  ✗ {error}")
        return 1
    data=json.loads(args.manifest.read_text(encoding="utf-8"))
    print(f"validate-origins-source-manifest: {len(data['sources'])} pinned source(s) valid; no remote access or writes performed")
    return 0
if __name__=="__main__": raise SystemExit(main())
