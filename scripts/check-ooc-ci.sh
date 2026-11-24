#!/usr/bin/env bash
# Compatibility entry point: route OOC checks through the shared Commit Lifecycle Engine consumer.
set -euo pipefail

: "${GH_TOKEN:?GH_TOKEN is required}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

exec env \
  PLATFORM=github \
  TARGET_ORG="${GITHUB_OWNER:-OpenOS-Project-Ecosystem-OOC}" \
  TOKEN="$GH_TOKEN" GH_TOKEN="$GH_TOKEN" \
  SUBGROUPS_CONFIG="${SUBGROUPS_CONFIG:-${REPO_ROOT}/config/gitlab-subgroups-ooc.yml}" \
  API_URL="${API_URL:-https://api.github.com}" \
  REPO_FILTER="${REPO_FILTER:-}" \
  BUDGET_MINUTES="${BUDGET_MINUTES:-55}" \
  MIN_QUOTA="${MIN_QUOTA:-500}" \
  bash "${SCRIPT_DIR}/check-ci.sh"
