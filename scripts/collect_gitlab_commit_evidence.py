#!/usr/bin/env python3
"""Read-only GitLab commit evidence collector with fail-closed pagination."""
from __future__ import annotations
import argparse, json, os, re, sys
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlparse, urlencode, urlunparse
from urllib.request import Request, urlopen
MAX_PAGES = 1000
class CollectionError(RuntimeError): pass
def _validate_url(url, api_root, project_path):
    parsed, root = urlparse(url), urlparse(api_root)
    if parsed.scheme != "https" or parsed.hostname != root.hostname or parsed.port != root.port or parsed.username or parsed.password:
        raise CollectionError("pagination link leaves the configured HTTPS GitLab host")
    expected = f"{root.path.rstrip('/')}/projects/{quote(project_path, safe='')}/repository/commits/"
    if not parsed.path.startswith(expected):
        raise CollectionError("pagination link escapes the requested project commit endpoint")
def _get_json(url, token, opener=urlopen):
    headers = {"Accept":"application/json","User-Agent":"Fork-Sync-All-Commit-Lifecycle-Engine"}
    if token: headers["PRIVATE-TOKEN"] = token
    try:
        with opener(Request(url, headers=headers, method="GET"), timeout=30) as response:
            raw, next_page = response.read(), response.headers.get("X-Next-Page", "")
    except HTTPError as exc: raise CollectionError(f"GitLab API returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError) as exc: raise CollectionError(f"GitLab API request failed: {exc}") from exc
    try: payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc: raise CollectionError("GitLab API returned malformed JSON") from exc
    return payload, next_page
def _with_page(url, page):
    parsed = urlparse(url)
    query = [(k,v) for k,v in parse_qsl(parsed.query, keep_blank_values=True) if k != "page"]
    query.append(("page", page))
    return urlunparse(parsed._replace(query=urlencode(query)))
def _collect_pages(url, api_root, project_path, token, opener=urlopen):
    records, visited, count = [], set(), 0
    while url:
        _validate_url(url, api_root, project_path)
        if url in visited: raise CollectionError("pagination loop detected")
        visited.add(url); count += 1
        if count > MAX_PAGES: raise CollectionError("pagination exceeded safety limit")
        payload, next_page = _get_json(url, token, opener)
        if not isinstance(payload, list): raise CollectionError("GitLab commit-status response has an unexpected shape")
        if any(not isinstance(item, dict) for item in payload): raise CollectionError("GitLab commit-status response contains a malformed record")
        records.extend(payload)
        if next_page:
            if not re.fullmatch(r"[0-9]+", next_page): raise CollectionError("GitLab returned an invalid X-Next-Page value")
            url = _with_page(url, next_page)
        else: url = ""
    return records
def collect(project_path, commit_sha, token=None, api_root="https://gitlab.com/api/v4", opener=urlopen):
    segments = project_path.split("/") if isinstance(project_path, str) else []
    if len(segments) < 2 or any(not part or part in {".", ".."} or "\\" in part for part in segments):
        raise ValueError("project_path must be a safe GitLab namespace/project path")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", commit_sha): raise ValueError("commit_sha must be a full 40-character hexadecimal SHA")
    root = api_root.rstrip("/")
    parsed_root = urlparse(root)
    if parsed_root.scheme != "https" or not parsed_root.hostname or parsed_root.username or parsed_root.password or parsed_root.query or parsed_root.fragment:
        raise ValueError("api_root must be an HTTPS GitLab API root without credentials, query, or fragment")
    url = f"{root}/projects/{quote(project_path, safe='')}/repository/commits/{commit_sha}/statuses?all=true&per_page=100&page=1"
    errors, statuses = [], []
    try: statuses = _collect_pages(url, root, project_path, token, opener)
    except CollectionError as exc: errors.append(f"commit-statuses: {exc}")
    latest = {}
    for item in statuses:
        name, timestamp, state = item.get("name"), item.get("updated_at") or item.get("created_at"), item.get("status")
        if not isinstance(name, str) or not name.strip() or not isinstance(state, str):
            errors.append("commit-statuses: malformed name or status"); continue
        if not isinstance(timestamp, str):
            errors.append(f"commit-statuses: missing timestamp for context {name}"); continue
        try:
            parsed_time = datetime.fromisoformat(timestamp.replace("Z","+00:00"))
            if parsed_time.tzinfo is None: raise ValueError("timestamp has no timezone")
        except ValueError:
            errors.append(f"commit-statuses: invalid timestamp for context {name}"); continue
        previous = latest.get(name)
        if previous is None: latest[name] = item; continue
        previous_timestamp = previous.get("updated_at") or previous.get("created_at")
        try:
            previous_time = datetime.fromisoformat(previous_timestamp.replace("Z","+00:00"))
            if previous_time.tzinfo is None: raise ValueError("timestamp has no timezone")
        except (AttributeError, ValueError):
            errors.append(f"commit-statuses: ambiguous timestamp for context {name}"); continue
        if parsed_time > previous_time: latest[name] = item
        elif parsed_time == previous_time and state != previous.get("status"):
            errors.append(f"commit-statuses: conflicting states at same timestamp for context {name}")
    normalized = [{"context":name,"state":item["status"],"updated_at":item.get("updated_at") or item.get("created_at"),"target_url":item.get("target_url")} for name,item in sorted(latest.items())]
    return {"schema_version":"1.0","provider":"gitlab","repository":project_path,"commit_sha":commit_sha.lower(),
            "observed_at":datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),
            "collection_complete":not errors,"check_runs":[],"commit_statuses":normalized,"errors":errors}
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",required=True,help="GitLab namespace/project path")
    parser.add_argument("--commit-sha",required=True,help="full 40-character SHA")
    parser.add_argument("--api-root",default=os.environ.get("GITLAB_API_ROOT","https://gitlab.com/api/v4"))
    parser.add_argument("--output",help="write JSON to this path instead of stdout")
    args=parser.parse_args(); token=os.environ.get("GITLAB_TOKEN") or os.environ.get("GITLAB_ACCESS_TOKEN")
    try: observation=collect(args.project,args.commit_sha,token,args.api_root)
    except (ValueError,CollectionError) as exc:
        observation={"schema_version":"1.0","provider":"gitlab","repository":args.project,"commit_sha":args.commit_sha,
                     "observed_at":datetime.now(timezone.utc).isoformat(),"collection_complete":False,
                     "check_runs":[],"commit_statuses":[],"errors":[str(exc)]}
    rendered=json.dumps(observation,indent=2,sort_keys=True)+"\n"
    if args.output:
        with open(args.output,"w",encoding="utf-8") as stream: stream.write(rendered)
    else: sys.stdout.write(rendered)
    return 0 if observation["collection_complete"] else 2
if __name__=="__main__": raise SystemExit(main())
