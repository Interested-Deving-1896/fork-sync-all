#!/usr/bin/env bash
#
# For every repo present on both UPSTREAM_OWNER and OSP_ORG, ensures:
#   1. mirror-osp-to-ooc.yaml is present and active on the OSP repo
#   2. mirror.yaml is disabled on the OSP repo (OSP is not the push source)
#   3. MIRROR_TOKEN secret is set on the OSP repo
#   4. All mirror workflows are disabled on the OOC repo (terminal destination)
#
# Requires: GH_TOKEN (repo + workflow + admin:org scopes), UPSTREAM_OWNER,
#           OSP_ORG, OOC_ORG
#
set -uo pipefail

: "${GH_TOKEN:?GH_TOKEN is required}"
: "${UPSTREAM_OWNER:?UPSTREAM_OWNER is required}"
: "${OSP_ORG:?OSP_ORG is required}"
: "${OOC_ORG:?OOC_ORG is required}"

DRY_RUN="${DRY_RUN:-false}"
REPO_FILTER="${REPO_FILTER:-}"

# Keep setup administration separate from the recurring downstream mirror identity.
# MIRROR_TOKEN should have only Contents: write on the required OOC destinations.
if [[ "$DRY_RUN" != "true" && "$DRY_RUN" != "1" ]]; then
  if [[ -z "${MIRROR_TOKEN:-}" ]]; then
    echo "error: MIRROR_TOKEN must be a separate least-privilege credential" >&2
    exit 1
  fi
  if [[ "$MIRROR_TOKEN" == "$GH_TOKEN" ]]; then
    echo "error: SYNC_TOKEN and MIRROR_TOKEN must be different credentials" >&2
    exit 1
  fi
fi

API="https://api.github.com"
AUTH_FILE="$(mktemp "${TMPDIR:-/tmp}/fsa-gh-auth.XXXXXX")"
chmod 600 "$AUTH_FILE"
printf 'Authorization: token %s' "$GH_TOKEN" > "$AUTH_FILE"
AUTH_HEADER="@${AUTH_FILE}"
ACCEPT_HEADER="Accept: application/vnd.github+json"
trap 'rm -f -- "$AUTH_FILE"' EXIT

# ── Budget guard ─────────────────────────────────────────────────────────────
source "$(dirname "${BASH_SOURCE[0]}")/includes/budget.sh"
budget_init

# Repos the script must never touch (have custom mirror setups)
EXCLUDED_REPOS=(
  "fork-sync-all"
  "org-mirror"
)

is_excluded() {
  local repo="$1"
  for excluded in "${EXCLUDED_REPOS[@]}"; do
    [[ "$repo" == "$excluded" ]] && return 0
  done
  return 1
}

api_get() {
  curl --disable --silent \
    -H "$AUTH_HEADER" \
    -H "$ACCEPT_HEADER" \
    "$@"
}

api_put() {
  local url="$1"; shift
  curl --disable --silent -o /dev/null -w "%{http_code}" \
    -X PUT \
    -H "$AUTH_HEADER" \
    -H "$ACCEPT_HEADER" \
    -H "Content-Type: application/json" \
    "$url" "$@"
}

# ── Encrypt a secret value using the repo's public key ───────────────────────
set_secret() {
  local repo="$1" secret_name="$2" secret_value="$3"

  # Token and secret value travel over private inherited descriptors, never argv.
  python3 - "$repo" "$secret_name" 3< <(printf '%s' "$GH_TOKEN") 4< <(printf '%s' "$secret_value") <<'PYEOF'
import os, sys, base64, json, urllib.request, urllib.error
from nacl.public import PublicKey, SealedBox

repo, secret_name = sys.argv[1], sys.argv[2]
token = os.fdopen(3, "r").read()
secret_value = os.fdopen(4, "r").read()
headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github+json"}
api = "https://api.github.com"

# Fetch public key
req = urllib.request.Request(f"{api}/repos/{repo}/actions/secrets/public-key", headers=headers)
with urllib.request.urlopen(req, timeout=20) as r:
    pk = json.loads(r.read())

key_id = pk["key_id"]
pub_key_bytes = base64.b64decode(pk["key"])
box = SealedBox(PublicKey(pub_key_bytes))
encrypted_b64 = base64.b64encode(box.encrypt(secret_value.encode())).decode()

payload = json.dumps({"encrypted_value": encrypted_b64, "key_id": key_id}).encode()
req2 = urllib.request.Request(
    f"{api}/repos/{repo}/actions/secrets/{secret_name}",
    data=payload, method="PUT",
    headers={**headers, "Content-Type": "application/json"})
try:
    with urllib.request.urlopen(req2, timeout=20) as r:
        print(f"    secret {secret_name}: set (HTTP {r.status})")
except urllib.error.HTTPError as e:
    print(f"    secret {secret_name}: FAILED (HTTP {e.code})")
    sys.exit(1)
PYEOF
}

# ── Workflow file content generators ─────────────────────────────────────────
mirror_osp_to_ooc_content() {
  local repo="$1"
  cat <<YAML
name: Mirror to OpenOS-Project-Ecosystem-OOC

# Sync chain:
#   ${UPSTREAM_OWNER}  ->(upstream mirror.yaml)->  ${OSP_ORG}
#   ${OSP_ORG}  ->(this file)->  ${OOC_ORG}

on:
  push:
    branches: ["**"]
    tags: ["**"]
  schedule:
    # Runs 15 minutes after the upstream->OSP sync to allow OSP to settle
    - cron: "15 * * * *"
  workflow_dispatch:

permissions:
  contents: read

jobs:
  mirror:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    # Only run when executing in the OSP repo — no-op if mirrored elsewhere
    if: github.repository == '${OSP_ORG}/${repo}'
    steps:
      - name: Checkout full history
        uses: actions/checkout@9c091bb21b7c1c1d1991bb908d89e4e9dddfe3e0 # ratchet:actions/checkout@v7
        with:
          fetch-depth: 0
          persist-credentials: false

      - name: Fetch all branches and tags
        run: git fetch --all --tags --prune

      - name: Push mirror to ${OOC_ORG}
        env:
          MIRROR_TOKEN: \${{ secrets.MIRROR_TOKEN }}
        run: |
          askpass="$(mktemp)"
          chmod 700 "$askpass"
          cat > "$askpass" <<'ASKPASS'
          #!/usr/bin/env sh
          case "$1" in
            *Username*) printf '%s\\n' "x-access-token" ;;
            *Password*) printf '%s\\n' "$MIRROR_TOKEN" ;;
            *) exit 1 ;;
          esac
          ASKPASS
          export GIT_ASKPASS="$askpass"
          export GIT_TERMINAL_PROMPT=0
          trap 'rm -f -- "$askpass"' EXIT

          git remote add mirror \\
            "https://github.com/${OOC_ORG}/${repo}.git"

          git push mirror --all --force
          git push mirror --tags --force
YAML
}

# ── Per-repo setup ────────────────────────────────────────────────────────────
setup_repo() {
  local repo="$1" default_branch="$2"
  local osp_repo="${OSP_ORG}/${repo}"
  local ooc_repo="${OOC_ORG}/${repo}"
  local changed=false

  # ── 1. Ensure mirror-osp-to-ooc.yaml is present and correct on OSP ────────
  local wf_path=".github/workflows/mirror-osp-to-ooc.yaml"
  local existing_sha desired_content current_content

  desired_content=$(mirror_osp_to_ooc_content "$repo")

  existing_sha=$(api_get \
    "${API}/repos/${osp_repo}/contents/${wf_path}?ref=${default_branch}" | \
    jq -r '.sha // empty')

  if [[ -n "$existing_sha" ]]; then
    current_content=$(api_get \
      "${API}/repos/${osp_repo}/contents/${wf_path}?ref=${default_branch}" | \
      jq -r '.content' | base64 -d 2>/dev/null)
    if [[ "$current_content" == "$desired_content" ]]; then
      echo "    mirror-osp-to-ooc.yaml: up to date"
    else
      # Update
      local encoded payload http_code
      encoded=$(echo "$desired_content" | base64 -w 0)
      payload=$(jq -n \
        --arg msg "ci: update mirror-osp-to-ooc.yaml [auto]" \
        --arg content "$encoded" \
        --arg sha "$existing_sha" \
        --arg branch "$default_branch" \
        '{message: $msg, content: $content, sha: $sha, branch: $branch}')
      http_code=$(api_put \
        "${API}/repos/${osp_repo}/contents/${wf_path}" -d "$payload")
      echo "    mirror-osp-to-ooc.yaml: updated (HTTP $http_code)"
      changed=true
    fi
  else
    # Create
    local encoded payload http_code
    encoded=$(echo "$desired_content" | base64 -w 0)
    payload=$(jq -n \
      --arg msg "ci: add mirror-osp-to-ooc.yaml [auto]" \
      --arg content "$encoded" \
      --arg branch "$default_branch" \
      '{message: $msg, content: $content, branch: $branch}')
    http_code=$(api_put \
      "${API}/repos/${osp_repo}/contents/${wf_path}" -d "$payload")
    echo "    mirror-osp-to-ooc.yaml: created (HTTP $http_code)"
    changed=true
  fi

  # ── 2. Disable mirror.yaml on OSP if active ───────────────────────────────
  local wf_id state
  wf_id=$(api_get "${API}/repos/${osp_repo}/actions/workflows" | \
    jq -r '.workflows[] | select(.path == ".github/workflows/mirror.yaml") | .id')
  if [[ -n "$wf_id" && "$wf_id" != "null" ]]; then
    state=$(api_get "${API}/repos/${osp_repo}/actions/workflows/${wf_id}" | \
      jq -r '.state')
    if [[ "$state" == "active" ]]; then
      local http_code
      http_code=$(api_put \
        "${API}/repos/${osp_repo}/actions/workflows/${wf_id}/disable")
      echo "    mirror.yaml on OSP: disabled (HTTP $http_code)"
      changed=true
    else
      echo "    mirror.yaml on OSP: already disabled"
    fi
  fi

  # ── 3. Set MIRROR_TOKEN secret on OSP ─────────────────────────────────────
  # Check if secret already exists before setting to avoid unnecessary updates
  local secret_exists
  secret_exists=$(api_get "${API}/repos/${osp_repo}/actions/secrets" | \
    jq -r '.secrets[] | select(.name == "MIRROR_TOKEN") | .name')
  if [[ -z "$secret_exists" ]]; then
    set_secret "$osp_repo" "MIRROR_TOKEN" "$MIRROR_TOKEN"
    changed=true
  else
    echo "    secret MIRROR_TOKEN: already present"
  fi

  # ── 4. Disable all mirror workflows on OOC ────────────────────────────────
  while IFS= read -r wf_id; do
    [[ -z "$wf_id" ]] && continue
    local http_code
    http_code=$(api_put \
      "${API}/repos/${ooc_repo}/actions/workflows/${wf_id}/disable")
    echo "    mirror workflow on OOC (id=$wf_id): disabled (HTTP $http_code)"
    changed=true
  done < <(api_get "${API}/repos/${ooc_repo}/actions/workflows" | \
    jq -r '.workflows[] | select((.path | contains("mirror")) and .state == "active") | .id')

  $changed && echo "    status: updated" || echo "    status: no changes needed"
}

# ── main ─────────────────────────────────────────────────────────────────────

echo "Fetching repos present on both ${UPSTREAM_OWNER} and ${OSP_ORG}..."

# Get all OSP repos via GraphQL (1 call) — replaces paginated REST
mapfile -t osp_repos < <(
  _cursor="" _has_next=true
  while [[ "$_has_next" == "true" ]]; do
    _after=""
    [[ -n "$_cursor" ]] && _after=", after: \\\"${_cursor}\\\""
    _result=$(curl -sf \
      -H "Authorization: token ${GH_TOKEN}" \
      -H "Content-Type: application/json" \
      "${API}/graphql" \
      -d "{\"query\":\"{ organization(login: \\\"${OSP_ORG}\\\") { repositories(first: 100${_after}) { nodes { name } pageInfo { hasNextPage endCursor } } } }\"}" \
      2>/dev/null || echo "{}")
    echo "$_result" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for n in d.get('data',{}).get('organization',{}).get('repositories',{}).get('nodes',[]):
    print(n['name'])
" 2>/dev/null
    _has_next=$(echo "$_result" | python3 -c "
import json,sys
d=json.load(sys.stdin)
print('true' if d.get('data',{}).get('organization',{}).get('repositories',{}).get('pageInfo',{}).get('hasNextPage') else 'false')
" 2>/dev/null || echo "false")
    _cursor=$(echo "$_result" | python3 -c "
import json,sys
d=json.load(sys.stdin)
print(d.get('data',{}).get('organization',{}).get('repositories',{}).get('pageInfo',{}).get('endCursor',''))
" 2>/dev/null || echo "")
    [[ "$_has_next" != "true" ]] && break
  done
)

echo "Found ${#osp_repos[@]} repos on ${OSP_ORG}."

# Pre-fetch upstream existence + default branch for all repos in one GraphQL call
declare -A _UPSTREAM_EXISTS=()
declare -A _UPSTREAM_DEFAULT_BRANCH=()
if [[ ${#osp_repos[@]} -gt 0 ]]; then
  _aliases="" _i=0
  for _r in "${osp_repos[@]}"; do
    _aliases+="r${_i}: repository(owner: \\\"${UPSTREAM_OWNER}\\\", name: \\\"${_r}\\\") { name defaultBranchRef { name } } "
    (( _i++ )) || true
  done
  _upstream_result=$(curl -sf \
    -H "Authorization: token ${GH_TOKEN}" \
    -H "Content-Type: application/json" \
    "${API}/graphql" \
    -d "{\"query\":\"{ ${_aliases} }\"}" 2>/dev/null || echo "{}")
  while IFS='|' read -r _name _branch; do
    [[ -z "$_name" ]] && continue
    _UPSTREAM_EXISTS["$_name"]="true"
    _UPSTREAM_DEFAULT_BRANCH["$_name"]="${_branch:-main}"
  done < <(echo "$_upstream_result" | python3 -c "
import json,sys
for v in json.load(sys.stdin).get('data',{}).values():
    if not v: continue
    name = v.get('name','')
    ref  = v.get('defaultBranchRef') or {}
    branch = ref.get('name','main')
    print(f'{name}|{branch}')
" 2>/dev/null)
fi

echo ""
processed=0
skipped=0

for repo in "${osp_repos[@]}"; do
    budget_check "${repo}" || break
  [[ -z "$repo" ]] && continue
  [[ -n "$REPO_FILTER" && "$repo" != *"$REPO_FILTER"* ]] && continue

  if is_excluded "$repo"; then
    (( skipped++ )) || true
    continue
  fi

  # Check repo exists on upstream (from prefetch — no REST call)
  if [[ -z "${_UPSTREAM_EXISTS[$repo]:-}" ]]; then
    # Not an upstream repo — skip (may be OSP-native)
    (( skipped++ )) || true
    continue
  fi

  default_branch="${_UPSTREAM_DEFAULT_BRANCH[$repo]:-main}"

  echo "Setting up mirrors for: ${repo} (branch: ${default_branch})"
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "  [DRY_RUN] would run setup_repo for ${repo}"
    (( processed++ )) || true
    echo ""
    continue
  fi
  setup_repo "$repo" "$default_branch"
  (( processed++ )) || true
  echo ""
done

echo "========================================"
echo "  Mirror setup complete"
echo "  Repos processed: ${processed}"
echo "  Repos skipped:   ${skipped}"
echo "========================================"
budget_report
exit 0
