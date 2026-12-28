#!/usr/bin/env python3
"""Offline verification of a captured provider commit-metadata response receipt."""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from datetime import datetime
from urllib.parse import unquote, urlsplit
COMMIT=re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
HOSTS={"github":"api.github.com","gitlab":"gitlab.com"}
def canonical_repository(value,provider):
    try:
        u=urlsplit(value); host="github.com" if provider=="github" else "gitlab.com"
        if u.scheme!="https" or u.hostname!=host or u.username or u.password or u.port not in (None,443) or u.query or u.fragment or u.path.endswith("/") or not u.path.startswith("/") or "//" in u.path: return None
        parts=u.path[1:].split("/")
        if len(parts)<2 or any(not p or p in {".",".."} for p in parts) or (provider=="github" and len(parts)!=2): return None
        return parts
    except (TypeError,ValueError): return None
def request_ref(ref):
    for prefix in ("refs/heads/","refs/tags/"):
        if ref.startswith(prefix): return ref[len(prefix):]
    return ref
def verify_receipt(r):
    if not isinstance(r,dict): raise ValueError("receipt root must be an object")
    required={"schema_version","provider","repository_url","observed_ref","expected_commit","request_url","response_status","content_type","observed_at","tls_verified","response_body_raw","response_body_sha256"}
    missing,extra=sorted(required-r.keys()),sorted(r.keys()-required)
    if missing: raise ValueError("missing receipt fields: "+", ".join(missing))
    if extra: raise ValueError("unknown receipt fields: "+", ".join(extra))
    if r["schema_version"]!="1.0": raise ValueError("schema_version must be 1.0")
    p=r["provider"]
    if p not in HOSTS: raise ValueError("provider must be github or gitlab")
    repo=canonical_repository(r["repository_url"],p)
    if repo is None: raise ValueError("repository_url is not a canonical provider project URL")
    ref=r["observed_ref"]
    if not isinstance(ref,str) or not ref or ref.startswith("-"): raise ValueError("observed_ref must be a non-empty ref name")
    commit=r["expected_commit"]
    if not isinstance(commit,str) or not COMMIT.fullmatch(commit): raise ValueError("expected_commit must be a full lowercase 40- or 64-character object ID")
    try:
        u=urlsplit(r["request_url"])
        if u.scheme!="https" or u.hostname!=HOSTS[p] or u.username or u.password or u.port not in (None,443) or u.query or u.fragment: raise ValueError
        segments=[unquote(x) for x in u.path.split("/") if x]
    except (TypeError,ValueError): raise ValueError("request_url must be a canonical HTTPS provider API URL")
    ref=request_ref(ref)
    expected=(["repos",*repo,"commits",ref] if p=="github" else ["api","v4","projects","/".join(repo),"repository","commits",ref])
    if segments!=expected: raise ValueError("request_url does not identify the declared repository and observed ref")
    if r["response_status"]!=200: raise ValueError("response_status must be HTTP 200")
    ct=r["content_type"]
    if not isinstance(ct,str) or ct.split(";",1)[0].strip().lower()!="application/json": raise ValueError("content_type must be application/json")
    if r["tls_verified"] is not True: raise ValueError("tls_verified must record a successful TLS certificate verification")
    try:
        t=datetime.fromisoformat(r["observed_at"].replace("Z","+00:00"))
        if t.tzinfo is None: raise ValueError
    except (AttributeError,TypeError,ValueError): raise ValueError("observed_at must be an offset-aware ISO-8601 timestamp")
    raw=r["response_body_raw"]
    if not isinstance(raw,str): raise ValueError("response_body_raw must be the exact UTF-8 response body")
    digest="sha256:"+hashlib.sha256(raw.encode("utf-8")).hexdigest()
    if r["response_body_sha256"]!=digest: raise ValueError("response_body_sha256 does not match the captured raw response body")
    try: body=json.loads(raw)
    except json.JSONDecodeError as e: raise ValueError("response_body_raw is not valid JSON") from e
    if not isinstance(body,dict): raise ValueError("provider commit response must be a JSON object")
    returned=body.get("sha") if p=="github" else body.get("id")
    if returned!=commit: raise ValueError("provider response commit identity does not match expected_commit")
    return {"schema_version":"1.0","engine":"fsa-provider-metadata-receipt-verification","status":"captured_provider_metadata_receipt_consistent","provider":p,"repository_url":r["repository_url"],"observed_ref":r["observed_ref"],"request_url":r["request_url"],"expected_commit":commit,"returned_commit":returned,"response_body_sha256":digest,"response_status":200,"tls_verified_claim_recorded":True,"metadata_response_digest_verified":True,"provider_commit_identity_matches":True,"network_accessed_by_validator":False,"credentials_accessed":False,"archive_downloaded":False,"provenance_authenticated":False,"transport_claim_independently_verified":False}
def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("receipt"); a=ap.parse_args()
    try:
        with open(a.receipt,encoding="utf-8") as f: result=verify_receipt(json.load(f))
    except (OSError,json.JSONDecodeError,ValueError) as e:
        print(f"provider-metadata-receipt: rejected ({e})",file=sys.stderr); return 1
    print(json.dumps(result,indent=2,sort_keys=True)); return 0
if __name__=="__main__": raise SystemExit(main())
