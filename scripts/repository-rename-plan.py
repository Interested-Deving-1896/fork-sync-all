#!/usr/bin/env python3
"""Build a deterministic, read-only FSA repository rename plan."""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path
from typing import Any
SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
SHA = re.compile(r"^[a-fA-F0-9]{40}$")
SECRET_KEYS = {"token", "password", "secret", "private_key", "access_token", "api_key"}
def validate(data: Any) -> list[str]:
    errors=[]
    if not isinstance(data,dict): return ["manifest root must be a JSON object"]
    for key in ("schema_version","operation_id","provider","source","target","source_revision","dry_run"):
        if key not in data: errors.append(f"missing required field '{key}'")
    if data.get("schema_version")!="1.0": errors.append("schema_version must be '1.0'")
    if not isinstance(data.get("operation_id"),str) or not data.get("operation_id","").strip(): errors.append("operation_id must be a non-empty string")
    provider=data.get("provider")
    if not isinstance(provider,dict): errors.append("provider must be an object")
    else:
        for key in ("provider_id","host","repository_id"):
            value=provider.get(key)
            if not isinstance(value,(str,int)) or not str(value).strip(): errors.append(f"provider.{key} must be a non-empty immutable identity value")
    for endpoint in ("source","target"):
        value=data.get(endpoint)
        if not isinstance(value,dict): errors.append(f"{endpoint} must be an object"); continue
        for key in ("owner","name"):
            field=value.get(key)
            if not isinstance(field,str) or not SLUG.fullmatch(field): errors.append(f"{endpoint}.{key} must be a valid repository coordinate")
    source,target=data.get("source"),data.get("target")
    if isinstance(source,dict) and isinstance(target,dict):
        if source.get("owner")!=target.get("owner"): errors.append("owner transfer is outside this planner's scope; use a separately authorized operation")
        if source.get("name")==target.get("name"): errors.append("source and target repository names must differ")
    revision=data.get("source_revision")
    if not isinstance(revision,str) or not SHA.fullmatch(revision): errors.append("source_revision must be a full 40-character commit SHA")
    if data.get("dry_run") is not True: errors.append("only dry_run=true is accepted; execution is not implemented")
    def scan(value,path="$"):
        if isinstance(value,dict):
            for key,child in value.items():
                if key.lower() in SECRET_KEYS: errors.append(f"{path}.{key}: raw credentials are forbidden")
                scan(child,f"{path}.{key}")
        elif isinstance(value,list):
            for index,child in enumerate(value): scan(child,f"{path}[{index}]")
    scan(data)
    return errors
def build_plan(data):
    return {"schema_version":"1.0","operation_id":data["operation_id"],
      "provider":{"provider_id":data["provider"]["provider_id"],"host":data["provider"]["host"],"repository_id":str(data["provider"]["repository_id"])},
      "source":data["source"],"target":data["target"],"source_revision":data["source_revision"].lower(),
      "operation":"repository_slug_rename","dry_run":True,"execution_enabled":False,
      "provider_calls_performed":0,"provider_writes_performed":0,"status":"planned_pending_external_preflight",
      "blockers":["Provider target availability and permissions have not been queried.","Integration, webhook, package, workflow, fork and mirror inventories require provider evidence.","Independent review and separate exact-scope authorization are required before any apply implementation."],
      "steps":[{"id":"verify_immutable_identity","mode":"read_only"},{"id":"check_target_availability","mode":"read_only"},{"id":"inventory_integrations_and_references","mode":"read_only"},{"id":"prepare_documentation_migration","mode":"offline_plan"},{"id":"independent_review_and_exact_authorization","mode":"human_gate"}]}
def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("manifest"); parser.add_argument("--output"); args=parser.parse_args()
    try: data=json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc: print(f"repository-rename-plan: cannot read manifest: {exc}",file=sys.stderr); return 2
    errors=validate(data)
    if errors:
        print(f"repository-rename-plan: rejected ({len(errors)} validation error(s))",file=sys.stderr)
        for error in errors: print(f"  - {error}",file=sys.stderr)
        return 1
    rendered=json.dumps(build_plan(data),indent=2,sort_keys=True)+"\n"
    if args.output: Path(args.output).write_text(rendered,encoding="utf-8")
    else: sys.stdout.write(rendered)
    return 0
if __name__=="__main__": raise SystemExit(main())
