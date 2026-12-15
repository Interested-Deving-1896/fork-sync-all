#!/usr/bin/env python3
"""Deterministic validation and comparison of versioned FSA manifests."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path

class ManifestError(ValueError): pass

def validate_manifest(doc: object) -> dict:
    if not isinstance(doc,dict): raise ManifestError("manifest must be a JSON object")
    for key in ("schema_id","schema_version","manifest_id","kind"):
        if not isinstance(doc.get(key),str) or not doc[key].strip():
            raise ManifestError(f"{key} must be a non-empty string")
    if doc["schema_version"] != "1.0.0": raise ManifestError("unsupported schema_version")
    entries=doc.get("entries",[])
    if not isinstance(entries,list): raise ManifestError("entries must be an array")
    ids=[]
    for item in entries:
        if not isinstance(item,dict) or not isinstance(item.get("id"),str) or not item["id"].strip():
            raise ManifestError("each entry requires a non-empty id")
        ids.append(item["id"])
    if len(ids)!=len(set(ids)): raise ManifestError("entry IDs must be unique")
    canonical=json.dumps(doc,sort_keys=True,separators=(",",":"),ensure_ascii=False)
    return {"manifest_id":doc["manifest_id"],"kind":doc["kind"],"entry_count":len(entries),
            "canonical_sha256":hashlib.sha256(canonical.encode()).hexdigest(),
            "status":"valid","registration":"not_performed"}
def compare_manifests(left: object,right: object) -> dict:
    a=validate_manifest(left); b=validate_manifest(right)
    la={x["id"]:x for x in left.get("entries",[])}
    rb={x["id"]:x for x in right.get("entries",[])}
    return {"added":sorted(rb.keys()-la.keys()),"removed":sorted(la.keys()-rb.keys()),
            "changed":sorted(k for k in la.keys()&rb.keys() if la[k]!=rb[k]),
            "left_sha256":a["canonical_sha256"],"right_sha256":b["canonical_sha256"]}
def main():
    p=argparse.ArgumentParser(); p.add_argument("manifest",type=Path); p.add_argument("--compare",type=Path)
    a=p.parse_args()
    try:
        left=json.loads(a.manifest.read_text())
        out=validate_manifest(left) if a.compare is None else compare_manifests(left,json.loads(a.compare.read_text()))
        print(json.dumps(out,sort_keys=True))
    except (OSError,json.JSONDecodeError,ManifestError) as e: p.error(str(e))
if __name__=="__main__": main()
