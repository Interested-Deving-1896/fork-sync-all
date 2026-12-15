#!/usr/bin/env python3
"""Validate and order pinned reusable component graphs without fetching or activating them."""
from __future__ import annotations
import argparse, json, re
from pathlib import Path
SHA=re.compile(r"^[0-9a-f]{40}$")
class ComponentError(ValueError): pass
def validate_components(doc: object) -> dict:
    if not isinstance(doc,dict) or doc.get("schema_version")!="1.0.0":
        raise ComponentError("unsupported component graph schema")
    items=doc.get("components")
    if not isinstance(items,list): raise ComponentError("components must be an array")
    nodes={}
    for x in items:
        if not isinstance(x,dict): raise ComponentError("component must be an object")
        ident=x.get("id"); repo=x.get("repository"); rev=x.get("revision")
        if not isinstance(ident,str) or not ident or ident in nodes: raise ComponentError("component IDs must be unique non-empty strings")
        if not isinstance(repo,str) or "/" not in repo: raise ComponentError("repository must use owner/name form")
        if not isinstance(rev,str) or not SHA.fullmatch(rev): raise ComponentError("revision must be a full immutable SHA")
        deps=x.get("depends_on",[])
        if not isinstance(deps,list) or any(not isinstance(d,str) for d in deps): raise ComponentError("depends_on must be a string array")
        nodes[ident]={"repository":repo,"revision":rev,"depends_on":deps}
    for ident,x in nodes.items():
        if any(d not in nodes for d in x["depends_on"]): raise ComponentError(f"unknown dependency for {ident}")
    ordered=[]; temporary=set(); permanent=set()
    def visit(n):
        if n in temporary: raise ComponentError("dependency cycle detected")
        if n in permanent: return
        temporary.add(n)
        for d in sorted(nodes[n]["depends_on"]): visit(d)
        temporary.remove(n); permanent.add(n); ordered.append(n)
    for n in sorted(nodes): visit(n)
    return {"order":ordered,"components":[{"id":n,**nodes[n]} for n in ordered],
            "status":"valid","fetch":False,"activation":False,"provider_writes":False}
def main():
    p=argparse.ArgumentParser(); p.add_argument("manifest",type=Path); a=p.parse_args()
    try: print(json.dumps(validate_components(json.loads(a.manifest.read_text())),sort_keys=True))
    except (OSError,json.JSONDecodeError,ComponentError) as e: p.error(str(e))
if __name__=="__main__": main()
