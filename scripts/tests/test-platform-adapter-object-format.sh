#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=scripts/includes/platform-adapter.sh
source "${ROOT}/scripts/includes/platform-adapter.sh"

PA_PLATFORM=github
PA_HOST=https://github.com
PA_API=https://api.github.com
pa_api_get() {
  [[ "$1" == "https://api.github.com/repos/example/demo/hash-algorithm" ]] || return 1
  printf '%s\n' '{"hash_algorithm":"sha256"}'
}
[[ "$(pa_repo_object_format example demo)" == "sha256" ]]

MOCK_REPO_LOOKUP=present
pa_api_get() {
  case "$MOCK_REPO_LOOKUP" in
    present) PA_LAST_HTTP_CODE=200; printf '%s' '{"id":1}'; return 0 ;;
    missing) PA_LAST_HTTP_CODE=404; printf '%s' '{"message":"Not Found"}'; return 1 ;;
    denied) PA_LAST_HTTP_CODE=403; printf '%s' '{"message":"Forbidden"}'; return 1 ;;
  esac
}
pa_repo_exists example demo
MOCK_REPO_LOOKUP=missing
if pa_repo_exists example demo; then
  echo "404 repository lookup was reported as existing" >&2
  exit 1
else
  [[ "$?" -eq 1 ]]
fi
MOCK_REPO_LOOKUP=denied
if pa_repo_exists example demo; then
  echo "403 repository lookup was reported as existing" >&2
  exit 1
else
  [[ "$?" -eq 2 ]]
fi

PA_PLATFORM=gitlab
PA_HOST=https://gitlab.com
PA_API=https://gitlab.com/api/v4
if pa_repo_object_format example demo >/dev/null 2>&1; then
  echo "unverified GitLab object-format capability was accepted" >&2
  exit 1
fi

PA_PLATFORM=github
PA_HOST=https://github.com
PA_API=https://api.github.com
pa_repo_exists() { return 1; }
curl() {
  local arg
  for arg in "$@"; do
    [[ "$arg" == *'hash_algorithm'* && "$arg" == *'sha256'* ]] && { printf '201\n'; return 0; }
  done
  echo "GitHub create payload omitted hash_algorithm=sha256" >&2
  return 1
}
pa_create_repo example fresh "test repository" sha256

PA_PLATFORM=gitlab
PA_HOST=https://gitlab.com
PA_API=https://gitlab.com/api/v4
if pa_create_repo example unsupported "test repository" sha256 2>/dev/null; then
  echo "unsupported provider creation was accepted" >&2
  exit 1
fi

echo "platform-adapter Git object-format contract: ok"
