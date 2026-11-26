#!/usr/bin/env bash
# scripts/runner-status.sh — runner capacity and queue depth monitor
#
# Fetches all in_progress and queued workflow runs across the org and reports:
#   - Total in_progress (runner utilisation)
#   - Total queued (backlog depth)
#   - Per-workflow breakdown of queued runs
#   - Workflows with queue depth above QUEUE_DEPTH_WARN (default 3)
#   - Oldest queued run age (minutes)
#   - Exit 1 if BLOCK_ON_DEPTH=true and any workflow exceeds QUEUE_DEPTH_CRIT
#
# Writes a Markdown table to GITHUB_STEP_SUMMARY.
# Writes structured outputs to GITHUB_OUTPUT for downstream steps.
#
# Fetch strategy:
#   Uses GET /orgs/{org}/actions/runs?status=... — a single paginated stream
#   that returns runs across all repos in the org. This costs 1 REST call per
#   100 runs (typically 1-2 calls total) regardless of how many repos the org
#   has. The per-repo fallback that previously queried every repo individually
#   (~450 calls/hr) has been removed — it consumed the entire quota bucket.
#
#   If the org endpoint returns non-200 (token lacks org-level actions:read),
#   the script exits cleanly with a step-summary note rather than falling back.
#   Fix: grant the token org-level actions:read (classic PAT with `repo` scope
#   covers this; fine-grained PAT needs `actions: read` at org level).
#
# Quota guard:
#   Checks remaining quota before fetching. Exits cleanly if remaining < MIN_QUOTA
#   (default 100). This prevents burning the first calls of a reset window on a
#   visibility-only script when other workflows need the quota more urgently.
#
# Environment variables:
#   GH_TOKEN          — GitHub PAT (required)
#   ORG               — GitHub org to scan (default: Interested-Deving-1896)
#   MIN_QUOTA         — skip if core remaining < this value (default: 100)
#   QUEUE_DEPTH_WARN  — per-workflow queue depth warning threshold (default: 3)
#   QUEUE_DEPTH_CRIT  — per-workflow queue depth critical threshold (default: 8)
#   MAX_QUEUE_AGE_MIN — oldest queued run age (minutes) warning threshold (default: 20)
#   BLOCK_ON_DEPTH    — exit 1 if any workflow exceeds QUEUE_DEPTH_CRIT (default: false)
#   DRY_RUN           — report only, never exit 1 (default: false)

set -euo pipefail

info() { echo "[runner-status] $*" >&2; }
warn() { echo "[runner-status] WARN: $*" >&2; }

ORG="${ORG:-Interested-Deving-1896}"
MIN_QUOTA="${MIN_QUOTA:-100}"
QUEUE_DEPTH_WARN="${QUEUE_DEPTH_WARN:-3}"
QUEUE_DEPTH_CRIT="${QUEUE_DEPTH_CRIT:-8}"
MAX_QUEUE_AGE_MIN="${MAX_QUEUE_AGE_MIN:-20}"
BLOCK_ON_DEPTH="${BLOCK_ON_DEPTH:-false}"
DRY_RUN="${DRY_RUN:-false}"
GH_API="${GH_API:-https://api.github.com}"

OUTPUT="${GITHUB_OUTPUT:-/dev/null}"
SUMMARY="${GITHUB_STEP_SUMMARY:-}"
FETCH_ERROR_FILE="$(mktemp)"
trap 'rm -f "$FETCH_ERROR_FILE"' EXIT

write_unknown_snapshot() {
  [[ -z "${RUNNER_STATUS_JSON:-}" ]] && return 0
  RUNNER_STATUS_MODE="$2" RUNNER_STATUS_MESSAGE="$3" python3 - <<'PYEOF'
import datetime, json, os, pathlib
snapshot = {
    "schema_version": 1,
    "observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
    "organization": os.environ.get("ORG", ""),
    "fetch_mode": os.environ["RUNNER_STATUS_MODE"],
    "health_state": "unknown", "completeness": "unavailable",
    "quota_remaining": int(os.environ.get("RUNNER_STATUS_QUOTA", "0")),
    "counts": {"in_progress": 0, "queued": 0}, "oldest_queue_age_min": 0,
    "workflows": [], "in_progress": [], "queued": [],
    "collection_errors": [os.environ["RUNNER_STATUS_MESSAGE"]]
}
p = pathlib.Path(os.environ["RUNNER_STATUS_JSON"]); p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(snapshot, sort_keys=True, indent=2) + "\n", encoding="utf-8")
PYEOF
}
# ── Quota guard ───────────────────────────────────────────────────────────────
# Check remaining quota before doing anything. Runner status is visibility-only;
# it should not consume quota that other workflows need more urgently.
remaining=$(curl -sf \
  -H "Authorization: token ${GH_TOKEN}" \
  -H "Accept: application/vnd.github+json" \
  "${GH_API}/rate_limit" \
  2>/dev/null \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['resources']['core']['remaining'])" \
  2>/dev/null || echo "0")

info "Quota remaining: ${remaining} (min required: ${MIN_QUOTA})"

if [[ "$remaining" -lt "$MIN_QUOTA" ]]; then
  RUNNER_STATUS_QUOTA="$remaining" write_unknown_snapshot "unknown" "skipped" "quota below configured minimum"
  warn "Quota too low (${remaining} < ${MIN_QUOTA}) — skipping to preserve quota for higher-priority workflows."
  {
    echo "in_progress_total=0"
    echo "queued_total=0"
    echo "oldest_queue_age_min=0"
    echo "healthy=false"
    echo "health_state=unknown"
    echo "fetch_mode=skipped"
    echo "workflows_critical=none"
    echo "workflows_warning=none"
  } >> "$OUTPUT"
  if [[ -n "$SUMMARY" ]]; then
    {
      echo "## Runner Status — skipped (quota low)"
      echo ""
      echo "Remaining quota (${remaining}) is below threshold (${MIN_QUOTA}). Skipped to preserve quota."
    } >> "$SUMMARY"
  fi
  exit 0
fi

# ── Probe org endpoint ────────────────────────────────────────────────────────
info "Probing org endpoint for: ${ORG}"

probe_code=$(curl -sf -o /dev/null -w "%{http_code}" \
  -H "Authorization: token ${GH_TOKEN}" \
  -H "Accept: application/vnd.github+json" \
  "${GH_API}/orgs/${ORG}/actions/runs?status=queued&per_page=1" \
  2>/dev/null || echo "000")

if [[ "$probe_code" != "200" ]]; then
  RUNNER_STATUS_QUOTA="$remaining" write_unknown_snapshot "unknown" "unavailable" "org endpoint HTTP ${probe_code}"
  warn "Org endpoint returned HTTP ${probe_code} — token lacks org-level actions:read."
  warn "Fix: classic PAT with 'repo' scope, or fine-grained PAT with 'actions: read' at org level."
  warn "Per-repo fallback removed (burned ~450 REST calls/hr). Exiting cleanly."
  {
    echo "in_progress_total=0"
    echo "queued_total=0"
    echo "oldest_queue_age_min=0"
    echo "healthy=false"
    echo "health_state=unknown"
    echo "fetch_mode=unavailable"
    echo "workflows_critical=none"
    echo "workflows_warning=none"
  } >> "$OUTPUT"
  if [[ -n "$SUMMARY" ]]; then
    {
      echo "## Runner Status — unavailable"
      echo ""
      echo "Org endpoint returned HTTP \`${probe_code}\`. Token needs org-level \`actions:read\` scope."
      echo ""
      echo "Fix: classic PAT with \`repo\` scope, or fine-grained PAT with \`actions: read\` at org level."
    } >> "$SUMMARY"
  fi
  exit 0
fi

# ── Fetch runs via org endpoint ───────────────────────────────────────────────
# Single paginated stream across all repos — 1 REST call per 100 runs.
_fetch_org_runs() {
  local status="$1"
  local page=1
  local all_runs="[]"
  local max_pages="${MAX_RUN_PAGES:-20}"
  if ! [[ "$max_pages" =~ ^[1-9][0-9]*$ ]]; then
    warn "Invalid MAX_RUN_PAGES; using safe default 20"
    max_pages=20
  fi
  declare -A seen_pages=()

  while true; do
    local body msg batch count
    body=$(curl -sf \
      -H "Authorization: token ${GH_TOKEN}" \
      -H "Accept: application/vnd.github+json" \
      "${GH_API}/orgs/${ORG}/actions/runs?status=${status}&per_page=100&page=${page}" \
      2>/dev/null || echo '{"message":"curl_failed"}')

    msg=$(echo "$body" | python3 -c "import json,sys; print(json.load(sys.stdin).get('message',''))" 2>/dev/null || echo "__invalid_json__")
    if [[ -n "$msg" ]]; then
      warn "API error fetching ${status} runs (page ${page}): ${msg}" >&2
      printf "%s\n" "${status} page ${page}: API request failed or returned invalid JSON" >> "$FETCH_ERROR_FILE"
      break
    fi

    batch=$(echo "$body" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert isinstance(d,dict), "response is not an object"; runs=d.get("workflow_runs"); assert isinstance(runs,list), "workflow_runs is missing or not an array"; assert all(isinstance(x,dict) for x in runs), "workflow_runs contains a non-object record"; print(json.dumps(runs))' 2>/dev/null) || {
      warn "Malformed ${status} response on page ${page}" >&2
      printf "%s\\n" "${status} page ${page}: malformed response shape" >> "$FETCH_ERROR_FILE"
      break
    }
    count=$(echo "$batch" | python3 -c "import json,sys; print(len(json.load(sys.stdin)))")
    fingerprint=$(printf "%s" "$batch" | sha256sum | awk '{print $1}')
    if [[ "$count" -eq 100 && -n "${seen_pages[$fingerprint]:-}" ]]; then
      warn "Repeated full ${status} page ${page}; stopping pagination" >&2
      printf "%s\\n" "${status} page ${page}: repeated page detected" >> "$FETCH_ERROR_FILE"
      break
    fi
    seen_pages[$fingerprint]=1
    all_runs=$(python3 -c "import json,sys; print(json.dumps(json.loads(sys.argv[1]) + json.loads(sys.argv[2])))" "$all_runs" "$batch")

    [[ "$count" -lt 100 ]] && break
    if [[ "$page" -ge "$max_pages" ]]; then
      warn "Reached MAX_RUN_PAGES=${max_pages} for ${status}; result is partial" >&2
      printf "%s\\n" "${status}: page cap reached (${max_pages})" >> "$FETCH_ERROR_FILE"
      break
    fi
    (( page++ ))
  done

  echo "$all_runs"
}

info "Fetching runs for org: ${ORG}"
in_progress_json=$(_fetch_org_runs "in_progress")
queued_json=$(_fetch_org_runs "queued")
collection_partial=false
if [[ -s "$FETCH_ERROR_FILE" ]]; then
  collection_partial=true
fi

# ── Analyse ───────────────────────────────────────────────────────────────────
export IN_PROGRESS_JSON="$in_progress_json"
export QUEUED_JSON="$queued_json"

analysis=$(python3 - << 'PYEOF'
import json, sys, os, datetime

in_progress = json.loads(os.environ['IN_PROGRESS_JSON'])
queued      = json.loads(os.environ['QUEUED_JSON'])
warn_depth  = int(os.environ.get('QUEUE_DEPTH_WARN', '3'))
crit_depth  = int(os.environ.get('QUEUE_DEPTH_CRIT', '8'))
max_age_min = int(os.environ.get('MAX_QUEUE_AGE_MIN', '20'))
now         = datetime.datetime.utcnow()

by_workflow = {}
oldest_age_min = 0
oldest_workflow = ""
for run in queued:
    name = run.get('name') or str(run.get('workflow_id', 'unknown'))
    by_workflow.setdefault(name, []).append(run)
    created = run.get('created_at', '')
    if created:
        try:
            dt = datetime.datetime.strptime(created, '%Y-%m-%dT%H:%M:%SZ')
            age = int((now - dt).total_seconds() / 60)
            if age > oldest_age_min:
                oldest_age_min = age
                oldest_workflow = name
        except Exception:
            pass

rows = []
warnings = []
criticals = []
for wf_name, runs in sorted(by_workflow.items(), key=lambda x: -len(x[1])):
    depth = len(runs)
    if depth >= crit_depth:
        flag = "CRIT"
        criticals.append(wf_name)
    elif depth >= warn_depth:
        flag = "WARN"
        warnings.append(wf_name)
    else:
        flag = "OK"
    rows.append({"workflow": wf_name, "queued": depth, "flag": flag})

print(json.dumps({
    "in_progress_total":      len(in_progress),
    "queued_total":           len(queued),
    "oldest_queue_age_min":   oldest_age_min,
    "oldest_queued_workflow": oldest_workflow,
    "workflows_warning":      warnings,
    "workflows_critical":     criticals,
    "rows":                   rows,
    "healthy":                len(criticals) == 0 and oldest_age_min < max_age_min,
}))
PYEOF
)

# ── Parse results ─────────────────────────────────────────────────────────────
in_progress_total=$(echo "$analysis" | python3 -c "import json,sys; print(json.load(sys.stdin)['in_progress_total'])")
queued_total=$(echo "$analysis"      | python3 -c "import json,sys; print(json.load(sys.stdin)['queued_total'])")
oldest_age=$(echo "$analysis"        | python3 -c "import json,sys; print(json.load(sys.stdin)['oldest_queue_age_min'])")
oldest_wf=$(echo "$analysis"         | python3 -c "import json,sys; print(json.load(sys.stdin)['oldest_queued_workflow'])")
healthy=$(echo "$analysis"           | python3 -c "import json,sys; print(json.load(sys.stdin)['healthy'])")
if [[ "$collection_partial" == "true" ]]; then
  healthy="False"
fi
criticals=$(echo "$analysis"         | python3 -c "import json,sys; d=json.load(sys.stdin); print(', '.join(d['workflows_critical']) or 'none')")
warnings_list=$(echo "$analysis"     | python3 -c "import json,sys; d=json.load(sys.stdin); print(', '.join(d['workflows_warning']) or 'none')")

# ── Optional machine-readable runner snapshot ─────────────────────────────────
# Set RUNNER_STATUS_JSON to persist a sanitized snapshot for the event adapter.
if [[ -n "${RUNNER_STATUS_JSON:-}" ]]; then
  export RUNNER_STATUS_ANALYSIS="$analysis"
  export RUNNER_STATUS_FETCH_MODE="$([[ "$collection_partial" == "true" ]] && echo partial || echo org)"
  export RUNNER_STATUS_HEALTH_STATE="$([[ "$collection_partial" == "true" ]] && echo unknown || { [[ "$healthy" == "True" ]] && echo healthy || echo unhealthy; })"
  export RUNNER_STATUS_QUOTA="$remaining"
  export FETCH_ERROR_FILE
  export RUNNER_STATUS_ERRORS="$(python3 -c 'import pathlib,os; p=pathlib.Path(os.environ["FETCH_ERROR_FILE"]); print(json.dumps([x[:240] for x in p.read_text().splitlines()]))' 2>/dev/null || echo '[]')"
  python3 - <<'PYEOF'
import datetime, json, os, pathlib
analysis = json.loads(os.environ["RUNNER_STATUS_ANALYSIS"])
in_progress = json.loads(os.environ["IN_PROGRESS_JSON"])
queued = json.loads(os.environ["QUEUED_JSON"])
def safe_run(run):
    repo = run.get("repository") or {}
    return {k: run.get(k) for k in ("id", "name", "status", "created_at", "run_started_at",
                                     "workflow_id", "html_url") if run.get(k) is not None} | (
        {"repository": repo.get("full_name")} if repo.get("full_name") else {})
snapshot = {
    "schema_version": 1,
    "observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
    "organization": os.environ.get("ORG", ""),
    "fetch_mode": os.environ["RUNNER_STATUS_FETCH_MODE"],
    "health_state": os.environ["RUNNER_STATUS_HEALTH_STATE"],
    "completeness": "partial" if os.environ["RUNNER_STATUS_FETCH_MODE"] == "partial" else "complete",
    "quota_remaining": int(os.environ.get("RUNNER_STATUS_QUOTA", "0")),
    "counts": {"in_progress": len(in_progress), "queued": len(queued)},
    "oldest_queue_age_min": analysis["oldest_queue_age_min"],
    "workflows": analysis["rows"],
    "in_progress": [safe_run(x) for x in in_progress],
    "queued": [safe_run(x) for x in queued],
    "collection_errors": json.loads(os.environ.get("RUNNER_STATUS_ERRORS", "[]")),
}
path = pathlib.Path(os.environ["RUNNER_STATUS_JSON"])
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(snapshot, sort_keys=True, indent=2) + "\n", encoding="utf-8")
PYEOF
fi


info "in_progress=${in_progress_total}  queued=${queued_total}  oldest=${oldest_age}min  healthy=${healthy}"

# ── Write GITHUB_OUTPUT ───────────────────────────────────────────────────────
{
  echo "in_progress_total=${in_progress_total}"
  echo "queued_total=${queued_total}"
  echo "oldest_queue_age_min=${oldest_age}"
  echo "healthy=${healthy}"
  if [[ "$collection_partial" == "true" ]]; then
    echo "health_state=unknown"
    echo "fetch_mode=partial"
  elif [[ "$healthy" == "True" ]]; then
    echo "health_state=healthy"
    echo "fetch_mode=org"
  else
    echo "health_state=unhealthy"
    echo "fetch_mode=org"
  fi
  echo "workflows_critical=${criticals}"
  echo "workflows_warning=${warnings_list}"
} >> "$OUTPUT"

# ── Write step summary ────────────────────────────────────────────────────────
if [[ -n "$SUMMARY" ]]; then
  {
    echo "## Runner Status"
    echo ""
    if [[ "$collection_partial" == "true" ]]; then
      echo "⚠️ **Unknown / partial collection** — some pages could not be retrieved"
    elif [[ "$healthy" == "True" ]]; then
      echo "✅ **Healthy** — ${in_progress_total} running, ${queued_total} queued"
    elif [[ "$criticals" != "none" ]]; then
      echo "🔴 **Critical queue depth** — ${in_progress_total} running, ${queued_total} queued"
    else
      echo "⚠️ **Warning** — ${in_progress_total} running, ${queued_total} queued"
    fi
    echo ""
    echo "| Metric | Value |"
    echo "|---|---|"
    echo "| In progress | ${in_progress_total} |"
    echo "| Queued | ${queued_total} |"
    echo "| Oldest queued (min) | ${oldest_age} |"
    [[ -n "$oldest_wf" ]] && echo "| Oldest queued workflow | \`${oldest_wf}\` |"
    echo "| Warn threshold (per workflow) | ${QUEUE_DEPTH_WARN} |"
    echo "| Critical threshold (per workflow) | ${QUEUE_DEPTH_CRIT} |"
    if [[ "$collection_partial" == "true" ]]; then
      echo "| Fetch mode | partial |"
      echo "| Collection completeness | partial / unknown |"
    else
      echo "| Fetch mode | org |"
      echo "| Collection completeness | complete |"
    fi
    echo "| Quota remaining | ${remaining} |"
    echo ""

    row_count=$(echo "$analysis" | python3 -c "import json,sys; print(len(json.load(sys.stdin)['rows']))")
    if [[ "$row_count" -gt 0 ]]; then
      echo "### Queued by workflow"
      echo ""
      echo "| Workflow | Queued | Status |"
      echo "|---|---|---|"
      echo "$analysis" | python3 -c "
import json, sys
d = json.load(sys.stdin)
icons = {'OK': '✅', 'WARN': '⚠️', 'CRIT': '🔴'}
for row in d['rows']:
    icon = icons.get(row['flag'], '')
    print(f\"| \`{row['workflow']}\` | {row['queued']} | {icon} {row['flag']} |\")
"
      echo ""
    fi

    if [[ "$criticals" != "none" ]]; then
      echo "> 🔴 **Critical:** ${criticals}"
      echo ">"
      echo "> Queue depth ≥ ${QUEUE_DEPTH_CRIT}. Consider running \`queue-manager.yml\` or \`cancel-stale-runs.yml\`."
      echo ""
    fi
    if [[ "$warnings_list" != "none" ]]; then
      echo "> ⚠️ **Warning:** ${warnings_list}"
      echo ""
    fi
    if [[ "$oldest_age" -ge "$MAX_QUEUE_AGE_MIN" ]]; then
      echo "> ⚠️ Oldest queued run is ${oldest_age} min old (\`${oldest_wf}\`). \`queue-manager.yml\` evicts at ${QUEUE_DEPTH_WARN} min."
      echo ""
    fi
  } >> "$SUMMARY"
fi

# ── Exit code ─────────────────────────────────────────────────────────────────
if [[ "$BLOCK_ON_DEPTH" == "true" && "$DRY_RUN" != "true" && "$criticals" != "none" ]]; then
  warn "Critical queue depth detected: ${criticals}"
  exit 1
fi

info "Done."
