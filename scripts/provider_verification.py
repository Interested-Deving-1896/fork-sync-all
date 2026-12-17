#!/usr/bin/env python3
"""Offline provider identity, verification lifecycle, and mirror parity evaluator."""
from __future__ import annotations
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from typing import Any, Mapping
from urllib.parse import urlsplit, urlunsplit

PROVIDERS={"github","gitlab","gitea","forgejo","codeberg"}
KINDS={"user","organization","group","subgroup","workspace"}
SECRET=re.compile(r"(token|secret|password|authorization|private.?key|cookie)",re.I)

class ContractError(ValueError):
    pass

def _text(value: Any, label: str) -> str:
    if not isinstance(value,str) or not value.strip():
        raise ContractError(f"{label} must be a non-empty string")
    return value.strip()

def _safe(value: Any, path: str="$") -> None:
    if isinstance(value,Mapping):
        for key,child in value.items():
            if SECRET.search(str(key)):
                raise ContractError(f"secret-like field forbidden at {path}.{key}")
            _safe(child,f"{path}.{key}")
    elif isinstance(value,list):
        for i,child in enumerate(value):
            _safe(child,f"{path}[{i}]")

def normalize_host(value: str) -> str:
    parsed=urlsplit(_text(value,"host") if "://" in value else "https://"+_text(value,"host"))
    if parsed.scheme.lower()!="https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ContractError("host must be an HTTPS origin without credentials, query, or fragment")
    host=parsed.hostname.encode("idna").decode("ascii").lower()
    port=f":{parsed.port}" if parsed.port and parsed.port!=443 else ""
    return f"https://{host}{port}"

def normalize_identity(record: Mapping[str,Any]) -> dict[str,Any]:
    _safe(record)
    provider=_text(record.get("provider"),"provider").lower()
    if provider not in PROVIDERS: raise ContractError("unsupported provider")
    host=normalize_host(_text(record.get("host"),"host"))
    ns,repo=record.get("namespace"),record.get("repository")
    if not isinstance(ns,Mapping) or not isinstance(repo,Mapping): raise ContractError("namespace and repository must be objects")
    kind=_text(ns.get("kind"),"namespace.kind").lower()
    if kind not in KINDS: raise ContractError("unsupported namespace kind")
    nsid=_text(ns.get("id"),"namespace.id")
    nspath=_text(ns.get("path"),"namespace.path").strip("/")
    rid=_text(repo.get("id"),"repository.id")
    rpath=_text(repo.get("path"),"repository.path").strip("/")
    url=_text(repo.get("canonical_url"),"repository.canonical_url")
    parsed=urlsplit(url)
    if parsed.scheme.lower()!="https" or normalize_host(parsed.netloc)!=host or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ContractError("canonical_url must be HTTPS on declared host without credentials/query/fragment")
    canonical=urlunsplit(("https",parsed.netloc.lower(),parsed.path.rstrip("/"),"",""))
    key="|".join((provider,host,kind,nsid,rid))
    return {"provider":provider,"host":host,"namespace":{"kind":kind,"id":nsid,"path":nspath},
            "repository":{"id":rid,"path":rpath,"canonical_url":canonical},"identity_key":key}

def detect_identity_ambiguity(records: list[Mapping[str,Any]]) -> list[dict[str,Any]]:
    grouped={}
    for record in records:
        item=normalize_identity(record)
        grouped.setdefault(item["identity_key"],set()).add(item["repository"]["canonical_url"])
    return [{"identity_key":key,"canonical_urls":sorted(urls),"status":"ambiguous"}
            for key,urls in sorted(grouped.items()) if len(urls)>1]

def _time(value: Any):
    if not isinstance(value,str): return None
    try:
        parsed=datetime.fromisoformat(value.replace("Z","+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except ValueError: return None

def evaluate_verification(request: Mapping[str,Any], *, now: datetime|None=None) -> dict[str,Any]:
    _safe(request)
    identity=normalize_identity(request.get("identity",{}))
    checks,required=request.get("checks",[]),request.get("required_checks",[])
    if not isinstance(checks,list) or not isinstance(required,list) or not required:
        raise ContractError("checks and non-empty required_checks are required")
    if any(not isinstance(name,str) or not name.strip() for name in required) or len(set(required))!=len(required):
        raise ContractError("required_checks must contain unique non-empty strings")
    indexed={}
    for item in checks:
        if not isinstance(item,Mapping) or not isinstance(item.get("name"),str) or item["name"] in indexed:
            raise ContractError("checks must have unique named objects")
        indexed[item["name"]]=item
    if any(not isinstance(name,str) or not name.strip() for name in required): raise ContractError("invalid required check name")
    obs=request.get("observation",{})
    if not isinstance(obs,Mapping): raise ContractError("observation must be an object")
    freshness=request.get("freshness_seconds",3600)
    if not isinstance(freshness,int) or freshness<=0: raise ContractError("freshness_seconds must be positive")
    now=now or datetime.now(timezone.utc)
    stamp=_time(obs.get("observed_at"))
    failed=[n for n in required if n in indexed and indexed[n].get("result")=="fail"]
    malformed=[n for n in required if n in indexed and indexed[n].get("result") not in {"pass","fail"}]
    no_evidence=[n for n in required if n in indexed and
                 (not isinstance(indexed[n].get("evidence_ref"),str) or not indexed[n]["evidence_ref"].strip())]
    missing=[n for n in required if n not in indexed]
    permission=obs.get("permission_state","unknown")
    if failed: status,reason="failed","one or more mandatory checks failed"
    elif permission!="granted": status,reason="blocked","effective provider permissions are not explicitly granted"
    elif request.get("identity_ambiguous") is True or request.get("mapping_match") is not True:
        status,reason="unknown","provider identity or repository mapping is ambiguous/unconfirmed"
    elif stamp is None: status,reason="unknown","observation timestamp is missing or invalid"
    elif (now.astimezone(timezone.utc)-stamp).total_seconds()>freshness: status,reason="stale","observation exceeded freshness window"
    elif obs.get("coverage_complete") is not True or obs.get("pagination_complete") is not True:
        status,reason="partial","namespace coverage or pagination is incomplete"
    elif malformed or no_evidence: status,reason="unknown","mandatory result or evidence reference is invalid"
    elif missing: status,reason="verifying","mandatory checks are outstanding"
    else: status,reason="verified","all mandatory checks have fresh, complete, attributable evidence"
    refs=sorted({item["evidence_ref"] for item in checks if isinstance(item,Mapping) and isinstance(item.get("evidence_ref"),str) and item["evidence_ref"].strip()})
    return {"schema_version":"1.0","engine":"agnostic-provider-verification","status":status,"reason":reason,
            "identity":identity,"scope":sorted(required),"evidence_refs":refs,"observed_at":obs.get("observed_at"),
            "freshness_seconds":freshness,"verifier_version":"1.0.0","read_only":True}

def compare_mirror_parity(source: Mapping[str,Any], target: Mapping[str,Any], edge_policy: Mapping[str,Any]) -> dict[str,Any]:
    _safe(source); _safe(target); _safe(edge_policy)
    required=edge_policy.get("required_refs",[])
    if not isinstance(required,list) or not required: raise ContractError("edge policy requires required_refs")
    sr,tr=source.get("refs",{}),target.get("refs",{})
    if not isinstance(sr,Mapping) or not isinstance(tr,Mapping): raise ContractError("refs must be objects")
    sc=source.get("coverage_complete") is True and source.get("pagination_complete") is True
    tc=target.get("coverage_complete") is True and target.get("pagination_complete") is True
    missing=[ref for ref in required if ref not in sr or ref not in tr]
    mismatches=[{"ref":ref,"source":sr[ref],"target":tr[ref]} for ref in required if ref in sr and ref in tr and sr[ref]!=tr[ref]]
    if edge_policy.get("compare_tags") is True:
        st,tt=source.get("tags",{}),target.get("tags",{})
        if not isinstance(st,Mapping) or not isinstance(tt,Mapping): raise ContractError("tags must be objects")
        for name in sorted(set(st)|set(tt)):
            if name not in st or name not in tt: missing.append("tag:"+name)
            elif st[name]!=tt[name]: mismatches.append({"ref":"tag:"+name,"source":st[name],"target":tt[name]})
    status="partial" if not sc or not tc or missing else ("mismatch" if mismatches else "parity")
    result={"schema_version":"1.0","engine":"agnostic-mirror-parity","status":status,
            "edge_id":_text(edge_policy.get("edge_id"),"edge_id"),"required_refs":sorted(required),
            "missing_refs":sorted(missing),"mismatches":mismatches,"source_revision":source.get("revision"),
            "target_revision":target.get("revision"),"coverage":{"source_complete":sc,"target_complete":tc},
            "read_only":True,"remediation_authorized":False}
    result["finding_digest"]=sha256(json.dumps(result,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return result
