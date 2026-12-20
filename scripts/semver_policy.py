#!/usr/bin/env python3
"""FSA policy mapping over the canonical vendored UAAPI SemVer implementation."""
from __future__ import annotations
import importlib.util, json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
ENGINE_PATH=ROOT/"fsa-api"/"uaa"/"lib"/"semver.py"
SPEC=importlib.util.spec_from_file_location("uaapi_semver",ENGINE_PATH)
if SPEC is None or SPEC.loader is None: raise RuntimeError("canonical UAAPI SemVer module is unavailable")
SEMVER=importlib.util.module_from_spec(SPEC); sys.modules[SPEC.name]=SEMVER; SPEC.loader.exec_module(SEMVER)
CONTEXTS={"tag","release","mirror","ota","compatibility"}
def evaluate(request):
    if not isinstance(request,dict): raise SEMVER.SemVerError("request must be a JSON object")
    if type(request.get("schema_version")) is not int or request["schema_version"]!=1: raise SEMVER.SemVerError("schema_version must be integer 1")
    context=request.get("context")
    if context not in CONTEXTS: raise SEMVER.SemVerError("context must be one of: "+", ".join(sorted(CONTEXTS)))
    raw=request.get("version")
    if not isinstance(raw,str) or not raw: raise SEMVER.SemVerError("version must be a non-empty string")
    prefix=request.get("tag_prefix")
    if prefix is not None:
        if context!="tag": raise SEMVER.SemVerError("tag_prefix is valid only for tag context")
        if not isinstance(prefix,str) or not prefix or not raw.startswith(prefix): raise SEMVER.SemVerError("version does not start with the explicitly configured tag_prefix")
        raw=raw[len(prefix):]
    version=SEMVER.parse(raw)
    constraint=request.get("constraint")
    if constraint is None: constraint_result,decision="not_requested","version_valid"
    else:
        if not isinstance(constraint,str): raise SEMVER.SemVerError("constraint must be a string")
        matched=SEMVER.satisfies(version,constraint)
        constraint_result,decision=("match","constraint_match") if matched else ("no_match","constraint_mismatch")
    return {"schema_version":1,"status":"ok","decision":decision,"context":context,
      "input_version":request["version"],"normalized_version":version.text,"tag_prefix":prefix,
      "constraint":constraint,"constraint_result":constraint_result,"authorization":"not_evaluated",
      "artifact_integrity":"not_evaluated","compatibility":"not_evaluated","deployment_readiness":"not_evaluated"}
def main():
    try:
        print(json.dumps(evaluate(json.load(sys.stdin)),sort_keys=True,separators=(",",":"))); return 0
    except (SEMVER.SemVerError,json.JSONDecodeError,TypeError) as exc:
        print(json.dumps({"schema_version":1,"status":"error","decision":"blocked_invalid_input",
          "error":{"code":"invalid_policy_input","message":str(exc)}},sort_keys=True,separators=(",",":"))); return 2
if __name__=="__main__": raise SystemExit(main())
