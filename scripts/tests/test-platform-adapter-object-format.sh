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
    [[ "$arg" == *'hash_algorithm'* && "$arg" == *'sha256'* ]] && { printf '201\\n'; return 0; }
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
