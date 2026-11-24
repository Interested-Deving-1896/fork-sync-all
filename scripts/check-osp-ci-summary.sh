#!/usr/bin/env bash
# Summarizes JSON emitted by scripts/check-ci.sh and its legacy wrappers.
#
# --count          all non-green/unverified records (for reporting)
# --failure-count  actionable failures only (safe resolver gate)
# --repos          actionable repo names only; scope sentinels are excluded

set -uo pipefail

results="${1:?results JSON file required}"
mode="${2:-summary}"

case "$mode" in
  --count)
    RESULTS_FILE="$results" python3 -c "import json,os; print(len(json.load(open(os.environ['RESULTS_FILE']))))"
    ;;
  --failure-count)
    RESULTS_FILE="$results" python3 - <<'PYEOF'
import json, os
data = json.load(open(os.environ["RESULTS_FILE"]))
print(sum(1 for item in data
          if item.get("repo") != "*"
          and item.get("classification", "failure") == "failure"))
PYEOF
    ;;
  --repos)
    RESULTS_FILE="$results" python3 - <<'PYEOF'
import json, os
data = json.load(open(os.environ["RESULTS_FILE"]))
repos = []
for item in data:
    if item.get("repo") == "*":
        continue
    if item.get("classification", "failure") == "failure":
        repos.append(item.get("repo", ""))
print(" ".join(repo for repo in repos if repo))
PYEOF
    ;;
  *)
    RESULTS_FILE="$results" python3 - <<'PYEOF'
import json, os
data = json.load(open(os.environ["RESULTS_FILE"]))
count = len(data)
failures = sum(1 for item in data
               if item.get("repo") != "*"
               and item.get("classification", "failure") == "failure")
print("## Commit Lifecycle CI Status")
print("")
if count == 0:
    print("All checked repositories have complete, verified-success evidence.")
else:
    print(f"{count} repo(s) are non-green or unverified; {failures} have actionable failures.")
    print("")
    print("| Repo | Branch | Commit | Classification | Details |")
    print("|---|---|---|---|---|")
    for item in data:
        repo = item.get("full_repo") or item.get("repo", "unknown")
        branch = item.get("branch") or "—"
        sha = item.get("sha_short") or "—"
        url = item.get("url") or ""
        classification = item.get("classification", "failure")
        details = ", ".join(item.get("failures") or item.get("errors") or ["no details"])
        commit = f"{sha} ({url})" if url else sha
        print(f"| {repo} | {branch} | {commit} | {classification} | {details} |")
PYEOF
    ;;
esac
