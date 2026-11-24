#!/usr/bin/env bash
#
# trigger-readme-update.sh
#
# Dispatches update-readmes.yml for selected OSP-bound template consumers.
# This script is also called by .github/workflows/trigger-readme-update.yml;
# keep its environment-input handling aligned with that workflow.
#
# Safety:
#   - DRY_RUN from the workflow environment is honored (and --dry-run forces it).
#   - force_rewrite is always false: this dispatcher must never strip AI:skip
#     markers or migrate static/human-authored READMEs.
#   - README.md is globally excluded from template sync in any case.
#
# Usage:
#   GH_TOKEN=... bash scripts/trigger-readme-update.sh [--dry-run]
#
set -uo pipefail

: "${GH_TOKEN:?GH_TOKEN is required}"

DRY_RUN="${DRY_RUN:-false}"
[[ "${1:-}" == "--dry-run" ]] && DRY_RUN="true"
PROFILE="${PROFILE:-all}"

case "$PROFILE" in
  all|mirror|full|infra-core) ;;
  *)
    echo "Unsupported PROFILE '$PROFILE' (expected all, mirror, full, or infra-core)." >&2
    exit 2
    ;;
esac

OWNER="Interested-Deving-1896"
WORKFLOW="update-readmes.yml"
API="https://api.github.com"

# ── Check rate limit first ────────────────────────────────────────────────────

echo "Checking rate limit..."
rate_info=$(curl -s \
  -H "Authorization: token ${GH_TOKEN}" \
  -H "Accept: application/vnd.github+json" \
  "${API}/rate_limit")

remaining=$(echo "$rate_info" | python3 -c "import sys,json; print(json.load(sys.stdin)['resources']['core']['remaining'])" 2>/dev/null || echo "0")
reset_ts=$(echo "$rate_info" | python3 -c "import sys,json; print(json.load(sys.stdin)['resources']['core']['reset'])" 2>/dev/null || echo "0")
reset_human=$(date -d "@${reset_ts}" 2>/dev/null || date -r "${reset_ts}" 2>/dev/null || echo "unknown")

echo "  REST API remaining: ${remaining}/5000"
echo "  Resets at: ${reset_human}"

if [[ "$remaining" -lt 10 ]]; then
  echo ""
  echo "Rate limit too low (${remaining} remaining). Wait until ${reset_human} and retry."
  exit 1
fi

# ── Build repo list from the template-consumer registry ───────────────────────

echo ""
echo "Reading OSP-bound repos from config/template-consumers.yml (profile: ${PROFILE})..."

mapfile -t OSP_REPOS < <(python3 - "$PROFILE" <<'PYEOF'
import sys

profile = sys.argv[1]
allowed = {
    "all": {"full", "mirror", "infra-core"},
    "mirror": {"mirror"},
    "full": {"full"},
    "infra-core": {"infra-core"},
}[profile]

with open("config/template-consumers.yml", encoding="utf-8") as f:
    content = f.read()

consumers = []
current = {}
for line in content.splitlines():
    stripped = line.strip()
    if stripped.startswith("- name:"):
        if current:
            consumers.append(current)
        current = {"name": stripped.split(":", 1)[1].strip(), "profile": "full"}
    elif stripped.startswith("profile:") and current:
        current["profile"] = stripped.split(":", 1)[1].strip()
    elif stripped == "disabled: true" and current:
        current["disabled"] = True
if current:
    consumers.append(current)

for consumer in consumers:
    if consumer.get("disabled"):
        continue
    if consumer.get("profile", "full") in allowed:
        print(consumer["name"])
PYEOF
)

echo "  Found ${#OSP_REPOS[@]} matching repos"

# ── Trigger workflow in batches ───────────────────────────────────────────────

BATCH_SIZE=10
total=${#OSP_REPOS[@]}
batch_num=0
triggered=0

echo ""
if [[ "$DRY_RUN" == "true" ]]; then
  echo "DRY RUN MODE — dispatched workflows will detect changes without writing."
else
  echo "LIVE MODE — dispatched workflows may update AI-owned sections and metadata."
fi
echo "Force rewrite is disabled for this dispatcher."
echo "Triggering ${WORKFLOW} in batches of ${BATCH_SIZE}..."
echo ""

for (( i=0; i<total; i+=BATCH_SIZE )); do
  batch=("${OSP_REPOS[@]:$i:$BATCH_SIZE}")
  repos_input="${batch[*]}"
  (( batch_num++ ))

  echo "  Batch ${batch_num}: ${repos_input}"

  payload=$(python3 - "$repos_input" "$DRY_RUN" <<'PYEOF'
import json
import sys

print(json.dumps({
    "ref": "main",
    "inputs": {
        "repos": sys.argv[1],
        "priority_only": "false",
        "dry_run": sys.argv[2],
        "force_rewrite": "false",
    },
}))
PYEOF
)

  response=$(curl -s -w "\n%{http_code}" \
    -X POST \
    -H "Authorization: token ${GH_TOKEN}" \
    -H "Accept: application/vnd.github+json" \
    -H "X-GitHub-Api-Version: 2022-11-28" \
    "${API}/repos/${OWNER}/${REPO}/actions/workflows/${WORKFLOW}/dispatches" \
    -d "$payload")

  http_code=$(echo "$response" | tail -1)

  if [[ "$http_code" == "204" ]]; then
    echo "    ✅ Triggered (HTTP 204)"
    (( triggered++ ))
  else
    body=$(echo "$response" | sed '$d')
    echo "    ❌ Failed (HTTP ${http_code}): $(echo "$body" | python3 -c "import sys,json; print(json.load(sys.stdin).get('message','unknown'))" 2>/dev/null || echo "$body")"
  fi

  if (( i + BATCH_SIZE < total )); then
    echo "    Waiting 5s before next batch..."
    sleep 5
  fi
done

echo ""
echo "========================================"
echo "  README update trigger complete"
echo "  Repos targeted: ${total}"
echo "  Batches triggered: ${triggered}/${batch_num}"
echo "  Profile: ${PROFILE}"
echo "  Dry run: ${DRY_RUN}"
echo "  Force rewrite: false"
echo ""
echo "  Monitor runs at:"
echo "  https://github.com/${OWNER}/${REPO}/actions/workflows/${WORKFLOW}"
echo "========================================"
