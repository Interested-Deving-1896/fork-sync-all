#!/usr/bin/env bash
# POST /api/fsa/workflows/:name/run
# Provider-neutral, validated workflow dispatch. The planner is the source of
# truth for request mapping; provider transports consume its JSON output.
source "$(dirname "${BASH_SOURCE[0]}")/../../lib/fsa-adapter.sh"

WORKFLOW_NAME="${PATH_name:-}"
REF="${BODY_ref:-main}"
PLATFORM_OVERRIDE="${BODY_platform:-${QUERY_platform:-}}"
INPUTS_JSON="${BODY_inputs:-{}}"

if [[ -z "$WORKFLOW_NAME" ]]; then
  fsa_error "workflow name is required" 400
  exit 0
fi

if [[ -n "$PLATFORM_OVERRIDE" ]]; then
  fsa_platform_init "$PLATFORM_OVERRIDE"
fi

ACTIVE_PLATFORM="${PA_PLATFORM:-github}"

# Preserve GitHub's existing display-name lookup while resolving only to a
# repository-local workflow filename before the common planner runs.
if [[ "$ACTIVE_PLATFORM" == "github" ]]; then
  WORKFLOW_NAME=$(WORKFLOW_NAME="$WORKFLOW_NAME" WORKFLOWS_DIR="${_FSA_ROOT}/.github/workflows" python3 - <<'PY'
import os, pathlib, sys
try:
    import yaml
except Exception:
    print(os.environ["WORKFLOW_NAME"])
    raise SystemExit(0)
name = os.environ["WORKFLOW_NAME"]
root = pathlib.Path(os.environ["WORKFLOWS_DIR"])
for path in sorted((*root.glob("*.yml"), *root.glob("*.yaml"))):
    if path.name == name or path.stem == name:
        print(path.name)
        raise SystemExit(0)
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except Exception:
        continue
    if isinstance(data, dict) and data.get("name") == name:
        print(path.name)
        raise SystemExit(0)
print("")
PY
)
  if [[ -z "$WORKFLOW_NAME" ]]; then
    fsa_error "workflow not found" 404
    exit 0
  fi
fi
case "$ACTIVE_PLATFORM" in
  gitlab)
    DISPATCH_REPOSITORY="${FSA_GITLAB_GROUP:-openos-project/ops}/${FSA_REPO##*/}"
    ;;
  gitea|forgejo|codeberg)
    DISPATCH_REPOSITORY="${FSA_ORG}/${FSA_REPO##*/}"
    ;;
  *)
    DISPATCH_REPOSITORY="$FSA_REPO"
    ;;
esac

# Validate and normalize before any provider transport. Passing values as
# quoted argv entries keeps request text out of executable Python source.
if ! DISPATCH_PLAN=$(python3 "${_FSA_ROOT}/scripts/agnostic_workflow_dispatch_engine.py" \
    --platform "$ACTIVE_PLATFORM" \
    --repository "$DISPATCH_REPOSITORY" \
    --workflow "$WORKFLOW_NAME" \
    --ref "$REF" \
    --inputs-json "$INPUTS_JSON" 2>&1); then
  fsa_error "$DISPATCH_PLAN" 400
  exit 0
fi
export DISPATCH_PLAN ACTIVE_PLATFORM REF WORKFLOW_NAME

# ── GitLab: create a pipeline using the planner's exact variable mapping ──────
if [[ "$ACTIVE_PLATFORM" == "gitlab" ]]; then
  export PA_HOST="${PA_HOST:-https://gitlab.com}"
  python3 - <<'PY'
import json, os, sys, urllib.parse, urllib.request, urllib.error

try:
    plan = json.loads(os.environ["DISPATCH_PLAN"])
    host = os.environ["PA_HOST"].rstrip("/")
    token = os.environ.get("GITLAB_TOKEN", "")
    if not token:
        raise RuntimeError("GITLAB_TOKEN is not configured")
    project_path = plan["endpoint"].split("/projects/", 1)[1].rsplit("/pipeline", 1)[0]
    project_path = urllib.parse.unquote(project_path)
    project_url = f"{host}/api/v4/projects/{urllib.parse.quote(project_path, safe='')}"
    req = urllib.request.Request(project_url, headers={"PRIVATE-TOKEN": token})
    with urllib.request.urlopen(req, timeout=10) as response:
        project = json.loads(response.read())
    payload = json.dumps(plan["body"], separators=(",", ":")).encode()
    req = urllib.request.Request(
        f"{host}/api/v4/projects/{project['id']}/pipeline",
        data=payload,
        headers={"PRIVATE-TOKEN": token, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as response:
        result = json.loads(response.read())
    print(json.dumps({
        "ok": True, "platform": "gitlab", "pipeline_id": result.get("id"),
        "pipeline_url": result.get("web_url", ""), "ref": plan["body"]["ref"],
        "workflow": os.environ.get("WORKFLOW_NAME", ""),
        "correlation": "provider_response",
    }))
except urllib.error.HTTPError as exc:
    print(json.dumps({"ok": False, "code": exc.code, "error": exc.read().decode()}))
except Exception as exc:
    print(json.dumps({"ok": False, "code": 502, "error": str(exc)}))
PY
  exit 0
fi

# ── Gitea / Forgejo / Codeberg: consume the same plan contract ────────────────
if [[ "$ACTIVE_PLATFORM" == "gitea" || "$ACTIVE_PLATFORM" == "forgejo" || "$ACTIVE_PLATFORM" == "codeberg" ]]; then
  case "$ACTIVE_PLATFORM" in
    gitea)
      export DISPATCH_HOST="${PA_HOST:-}"
      export DISPATCH_TOKEN="${GITEA_TOKEN:-}"
      ;;
    forgejo)
      export DISPATCH_HOST="${PA_HOST:-}"
      export DISPATCH_TOKEN="${FORGEJO_TOKEN:-}"
      ;;
    codeberg)
      export DISPATCH_HOST="https://codeberg.org"
      export DISPATCH_TOKEN="${CODEBERG_TOKEN:-}"
      ;;
  esac
  python3 - <<'PY'
import json, os, urllib.request, urllib.error

try:
    plan = json.loads(os.environ["DISPATCH_PLAN"])
    host = os.environ["DISPATCH_HOST"].rstrip("/")
    token = os.environ.get("DISPATCH_TOKEN", "")
    if not host or not token:
        raise RuntimeError("provider host and token must be configured")
    payload = json.dumps(plan["body"], separators=(",", ":")).encode()
    req = urllib.request.Request(
        host + plan["endpoint"], data=payload,
        headers={"Authorization": "token " + token, "Content-Type": "application/json"},
        method=plan["method"],
    )
    with urllib.request.urlopen(req, timeout=20):
        pass
    print(json.dumps({
        "ok": True, "platform": plan["platform"], "workflow": os.environ["WORKFLOW_NAME"],
        "ref": plan["body"]["ref"], "correlation": "pending_provider_run_discovery",
    }))
except urllib.error.HTTPError as exc:
    print(json.dumps({"ok": False, "code": exc.code, "error": exc.read().decode()}))
except Exception as exc:
    print(json.dumps({"ok": False, "code": 502, "error": str(exc)}))
PY
  exit 0
fi

# ── GitHub Actions ────────────────────────────────────────────────────────────
workflow_file="$WORKFLOW_NAME"
[[ "$workflow_file" != *.yml && "$workflow_file" != *.yaml ]] && workflow_file="${workflow_file}.yml"
workflow_file=$(basename -- "$workflow_file")

toggle_key="$workflow_file"
if ! fsa_toggle_enabled "$toggle_key" 2>/dev/null; then
  fsa_error "workflow is disabled by toggle: $workflow_file" 403
  exit 0
fi

fsa_quota_check 50 || exit 0

# The provider body comes from the normalized plan, not shell interpolation.
GITHUB_BODY=$(python3 -c 'import json,os; print(json.dumps(json.loads(os.environ["DISPATCH_PLAN"])["body"],separators=(",",":")))' )
GITHUB_ENDPOINT=$(python3 -c 'import json,os; print(json.loads(os.environ["DISPATCH_PLAN"])["endpoint"])')

# Do not use fsa_api_post here: its legacy empty-object fallback conflates
# GitHub's valid 204 response with HTTP failures. Capture the HTTP status
# independently so only a real 2xx response can be reported as accepted.
response_file=$(mktemp) || {
  fsa_error "could not allocate a response buffer for GitHub dispatch" 500
  exit 0
}
if http_status=$(curl -sS -o "$response_file" -w '%{http_code}' -X POST \
    -H "Authorization: token ${GH_TOKEN}" \
    -H "Accept: application/vnd.github+json" \
    -H "Content-Type: application/json" \
    -d "$GITHUB_BODY" "${GH_API}${GITHUB_ENDPOINT}"); then
  curl_status=0
else
  curl_status=$?
fi
response_body=$(cat "$response_file")
rm -f "$response_file"

if [[ "$curl_status" -ne 0 ]]; then
  fsa_error "GitHub dispatch transport failed" 502
  exit 0
fi

# GitHub normally returns 204 with no body. A successful 2xx response is
# accepted, but exact run correlation remains pending; never guess latest.
if [[ "$http_status" =~ ^2[0-9][0-9]$ ]]; then
  python3 - <<'PY'
import json, os
plan = json.loads(os.environ["DISPATCH_PLAN"])
print(json.dumps({
    "ok": True, "accepted": True, "platform": "github",
    "workflow": os.environ["WORKFLOW_NAME"], "ref": plan["body"]["ref"],
    "run_url": None, "correlation": "pending",
    "message": "GitHub accepted the dispatch; exact run correlation is pending.",
}))
PY
else
  msg=$(printf '%s' "$response_body" | python3 -c 'import json,sys; raw=sys.stdin.read(); data=json.loads(raw) if raw else {}; print(data.get("message") or "GitHub rejected the workflow dispatch")' 2>/dev/null)
  fsa_error "${msg:-GitHub rejected the workflow dispatch} (HTTP ${http_status})" "${http_status:-502}"
fi
