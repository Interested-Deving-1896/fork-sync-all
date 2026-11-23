#!/usr/bin/env python3
"""GET-only inventory of submodules and tracked directories in registered consumers."""
from __future__ import annotations
import argparse, base64, json, os, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from directory_inventory import inventory_directories
try:
    import yaml
except ImportError:
    yaml = None

API = "https://api.github.com"
OWNER = "Interested-Deving-1896"

class ApiError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status

def github_get(path: str, token: str | None = None) -> dict[str, Any]:
    headers = {"Accept":"application/vnd.github+json", "X-GitHub-Api-Version":"2022-11-28",
               "User-Agent":"fork-sync-all-readonly-inventory"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(API + path, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ApiError(exc.code, exc.read().decode("utf-8","replace")[:500] or str(exc)) from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ApiError(0, str(exc)) from exc
    if not isinstance(data, dict):
        raise ApiError(0, "Non-object GitHub API response")
    return data

def resolve_repository(name: str) -> str:
    value = name.strip()
    if not value or value.startswith("/") or value.endswith("/") or value.count("/") > 1:
        raise ValueError("Invalid consumer repository name: " + repr(name))
    return value if "/" in value else OWNER + "/" + value

def load_consumers(path: str | Path) -> list[dict[str, Any]]:
    if yaml is None:
        raise RuntimeError("PyYAML is required")
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("consumers"), list):
        raise ValueError("Registry must contain a consumers list")
    out, seen = [], set()
    for item in raw["consumers"]:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            raise ValueError("Each consumer must have a name")
        full = resolve_repository(item["name"])
        if full.casefold() in seen:
            raise ValueError("Duplicate consumer: " + full)
        seen.add(full.casefold())
        out.append({**item, "repository": full})
    return out

def parse_gitmodules_paths(content: str | None) -> dict[str, dict[str, str]]:
    """Parse path/name/url metadata without treating it as proof of source identity."""
    if not content:
        return {}
    import configparser
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.read_string(content)
    result = {}
    for section in parser.sections():
        if not section.startswith('submodule '):
            continue
        path = parser.get(section, 'path', fallback='').strip()
        if path:
            result[path] = {
                "name": section[len('submodule '):].strip().strip('"'),
                "url": parser.get(section, 'url', fallback='').strip(),
            }
    return result


def reconcile_remote_manifest(manifest: dict[str, Any], gitmodules_paths: dict[str, Any],
                              gitlink_paths: set[str], directory_paths: set[str]) -> dict[str, Any]:
    """Compare declared subtree/submodule paths with immutable tree evidence."""
    findings = []
    declared_submodules = {}
    for item in manifest.get("submodules") or []:
        if isinstance(item, dict) and isinstance(item.get("path"), str):
            declared_submodules[item["path"]] = item
    umbrella = manifest.get("umbrella") or {}
    if isinstance(umbrella, dict) and umbrella.get("enabled") is True:
        prefix = str(umbrella.get("prefix") or "").strip("/")
        for item in umbrella.get("children") or []:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                path = "/".join(part for part in (prefix, item["name"]) if part)
                declared_submodules.setdefault(path, item)
    declared_paths = set(declared_submodules)
    gm_paths = set(gitmodules_paths)
    for path in sorted(declared_paths - gm_paths):
        findings.append({"kind":"manifest_submodule_missing_gitmodules","path":path})
    for path in sorted(gm_paths - declared_paths):
        findings.append({"kind":"gitmodules_submodule_missing_manifest","path":path})
    for path in sorted(declared_paths - gitlink_paths):
        findings.append({"kind":"manifest_submodule_missing_gitlink","path":path})
    for path in sorted(gitlink_paths - declared_paths):
        findings.append({"kind":"gitlink_missing_manifest_submodule","path":path})
    declared_subtrees = {}
    for item in manifest.get("subtrees") or []:
        if isinstance(item, dict):
            prefix = item.get("prefix")
            if isinstance(prefix, str) and prefix:
                declared_subtrees[prefix.strip("/")] = item
    for path in sorted(set(declared_subtrees) - directory_paths):
        findings.append({"kind":"manifest_subtree_prefix_missing_directory","path":path})
    return {
        "manifest_present": True,
        "declared_submodule_count": len(declared_paths),
        "declared_subtree_count": len(declared_subtrees),
        "findings": findings,
        "consistent": not findings,
        "limitations": [
            "Manifest declarations do not prove ownership, provenance, license, or source identity.",
            "Subtree presence is checked by path only; content and history are not fetched.",
        ],
    }


def inspect_consumer(entry: dict[str, Any], get: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    rec = {"repository":entry["repository"], "registry_name":entry["name"],
           "tier":entry.get("tier","managed"), "profile":entry.get("profile"),
           "disabled":bool(entry.get("disabled",False)), "delegated_to":entry.get("delegated_to"),
           "read_only":True, "status":"pending"}
    if rec["disabled"]:
        rec.update(status="disabled", reason="Disabled registry entry; not queried")
        return rec
    name = urllib.parse.quote(entry["repository"], safe="/")
    try:
        repo = get("/repos/" + name)
        branch = repo.get("default_branch")
        if not isinstance(branch,str) or not branch:
            raise ApiError(0,"Repository has no default_branch")
        commit = get("/repos/" + name + "/commits/" + urllib.parse.quote(branch,safe=""))
        head = commit.get("sha")
        tree_sha = (commit.get("commit") or {}).get("tree",{}).get("sha")
        if not isinstance(head,str) or not isinstance(tree_sha,str):
            raise ApiError(0,"Default branch commit/tree identity missing")
        tree = get("/repos/" + name + "/git/trees/" + tree_sha + "?recursive=1")
        if tree.get("truncated") or not isinstance(tree.get("tree"),list):
            raise ApiError(0,"Recursive tree missing or truncated")
        entries = tree["tree"]
        directory_report = inventory_directories(entries)
        links = sorted([{"path":x.get("path"),"commit":x.get("sha")}
                        for x in entries if x.get("mode")=="160000"], key=lambda x:x["path"] or "")
        gm = next((x for x in entries if x.get("path")==".gitmodules" and x.get("type")=="blob"),None)
        gm_text, gm_error = None, None
        if gm:
            try:
                blob = get("/repos/" + name + "/git/blobs/" + gm["sha"])
                gm_text = base64.b64decode(blob.get("content","")).decode("utf-8","replace")
            except (ApiError, ValueError) as exc:
                gm_error = str(exc)
        manifest_entry = next((x for x in entries if x.get("path")=="config/subtree-manifest.yml" and x.get("type")=="blob"),None)
        manifest_data, manifest_error = None, None
        if manifest_entry:
            try:
                manifest_blob = get("/repos/" + name + "/git/blobs/" + manifest_entry["sha"])
                manifest_text = base64.b64decode(manifest_blob.get("content","")).decode("utf-8","replace")
                if yaml is None:
                    raise ValueError("PyYAML unavailable for remote manifest parsing")
                parsed = yaml.safe_load(manifest_text)
                if not isinstance(parsed,dict):
                    raise ValueError("Remote subtree manifest is not a YAML mapping")
                manifest_data = parsed
            except (ApiError, ValueError, UnicodeError) as exc:
                manifest_error = str(exc)
        gm_paths = parse_gitmodules_paths(gm_text)
        gitlink_paths = {x["path"] for x in links if x.get("path")}
        directory_paths = {x["path"] for x in directory_report["directories"]}
        reconciliation = None
        if manifest_data is not None:
            reconciliation = reconcile_remote_manifest(manifest_data,gm_paths,gitlink_paths,directory_paths)
        status = "partial" if gm_error or manifest_error else (
            "warning" if bool(gm) != bool(links) or (reconciliation and not reconciliation["consistent"]) else "complete")
        rec.update(status=status, default_branch=branch, head=head, tree=tree_sha,
                   archived=bool(repo.get("archived",False)), private=bool(repo.get("private",False)),
                   gitlinks=links, directories=directory_report, gitmodules={"present":bool(gm),"blob_sha":gm.get("sha") if gm else None,
                   "content":gm_text,"error":gm_error,"declared_paths":gm_paths},
                   subtree_manifest={"present":bool(manifest_entry),"blob_sha":manifest_entry.get("sha") if manifest_entry else None,
                   "error":manifest_error,"reconciliation":reconciliation},
                   counts={"gitlinks":len(links),"gitmodules_present":bool(gm),
                           "directories":directory_report["directory_count"],
                           "manifest_findings":len(reconciliation["findings"]) if reconciliation else None},
                   evidence={"repository_api":"success","commit_api":"success","tree_api":"success",
                             "manifest_api":"success" if manifest_data is not None else "not_present" if not manifest_entry else "incomplete"})
    except ApiError as exc:
        status = {404:"not_found_or_inaccessible",403:"forbidden_or_rate_limited",0:"unavailable"}.get(exc.status,"api_error")
        rec.update(status=status,http_status=exc.status or None,reason=str(exc),
                   evidence={"remote_inventory_complete":False})
    return rec

def build_report(consumers: list[dict[str, Any]], get: Callable[[str],dict[str,Any]]) -> dict[str,Any]:
    records = [inspect_consumer(x,get) for x in consumers]
    counts = {}
    for x in records:
        counts[x["status"]] = counts.get(x["status"],0)+1
    queried = len(records)-counts.get("disabled",0)
    complete = counts.get("complete",0)+counts.get("warning",0)
    return {"schema_version":1,"generated_at":datetime.now(timezone.utc).isoformat(),
            "read_only":True,"registry":"config/template-consumers.yml","registry_entries":len(records),
            "queried_repositories":queried,
            "coverage":{"completed":complete,"incomplete":queried-complete,
                        "complete_fraction":round(complete/queried,4) if queried else 1.0},
            "status_counts":counts,"repositories":records,
            "safety":{"registry_membership_is_not_ownership":True,"no_remote_writes":True,
                      "no_submodule_initialization_or_fetch":True,"no_directory_or_pin_mutations":True,
                      "no_source_execution":True}}

def render_markdown(report: dict[str,Any]) -> str:
    lines=["# Registered consumer submodule and directory inventory","",
           "- Generated: "+report["generated_at"],
           "- Registry entries: "+str(report["registry_entries"]),
           "- Queried repositories: "+str(report["queried_repositories"]),
           "- Coverage complete: "+str(report["coverage"]["completed"])+"/"+str(report["registry_entries"]),
           "- Read-only: yes","","## Repository results","",
           "| Repository | Status | Default branch | HEAD | Gitlinks | Directories | .gitmodules |",
           "|---|---|---|---|---:|---:|---|"]
    for x in report["repositories"]:
        gm=x.get("gitmodules",{})
        lines.append("| {0} | {1} | {2} | {3} | {4} | {5} | {6} |".format(
            x["repository"],x["status"],x.get("default_branch","—"),(x.get("head") or "—")[:12],
            x.get("counts",{}).get("gitlinks","—"),x.get("counts",{}).get("directories","—"),
            "yes" if gm.get("present") else "no" if gm else "—"))
    lines += ["","## Safety boundaries","",
              "Registry membership is discovery metadata, not proof of ownership or provenance.",
              "The scan uses GET-only GitHub API calls. It does not initialize or fetch submodules,",
              "execute repository content, update pins, change directories, or write to scanned repositories.",
              "","## Incomplete and warning results",""]
    exceptional=[x for x in report["repositories"] if x["status"] not in ("complete","disabled")]
    lines += ["- **{0}** — {1}: {2}".format(x["status"],x["repository"],x.get("reason","metadata differs or is incomplete")) for x in exceptional] or ["- None."]
    return "\n".join(lines)+"\n"

def main() -> int:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--registry",default="config/template-consumers.yml")
    p.add_argument("--json-out",required=True); p.add_argument("--markdown-out",required=True)
    a=p.parse_args()
    try:
        report=build_report(load_consumers(a.registry),lambda path:github_get(path,os.environ.get("GITHUB_TOKEN")))
    except (OSError,RuntimeError,ValueError) as exc:
        print("inventory failed: "+str(exc),file=sys.stderr); return 2
    Path(a.json_out).write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    Path(a.markdown_out).write_text(render_markdown(report),encoding="utf-8")
    print(json.dumps({"coverage":report["coverage"],"status_counts":report["status_counts"]},sort_keys=True))
    return 0 if report["coverage"]["incomplete"]==0 else 1

if __name__=="__main__":
    raise SystemExit(main())
