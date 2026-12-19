#!/usr/bin/env bash
# Read-only expected-vs-existing architecture repository audit.
# Refuses to publish a definitive diff if the GitHub inventory is incomplete.
set -euo pipefail

export GH_TOKEN="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USER="Interested-Deving-1896"
EXPECTED="/tmp/expected_repos.txt"
EXISTING="/tmp/existing_repos.txt"
MISSING="/tmp/missing_repos.txt"
UNEXPECTED="/tmp/unexpected_repos.txt"

if [[ -z "$GH_TOKEN" ]]; then
  echo "ERROR: GH_TOKEN not set; inventory is incomplete." >&2
  exit 1
fi

echo "=== Repo Audit ==="
echo "Started: $(date -u)"
python3 "$SCRIPT_DIR/create-arch-repos.py" --dry-run \
  --arch amd64 arm64 armhf riscv64 s390x armel ppc64el mips64el loong64 i686 \
  2>&1 | grep "\[dry-run\] gh repo create" \
       | sed "s|.*${USER}/||" | sort -u > "$EXPECTED"
echo "Expected repos: $(wc -l < "$EXPECTED")"

: > "$EXISTING"
page=1
while true; do
  response_file="$(mktemp)"
  if ! gh api "users/${USER}/repos?per_page=100&page=${page}" > "$response_file"; then
    rm -f "$response_file"
    echo "ERROR: GitHub inventory failed on page $page; refusing partial audit." >&2
    exit 1
  fi
  if ! python3 - "$response_file" >> "$EXISTING" <<'PY'
import json, sys
with open(sys.argv[1], encoding="utf-8") as stream:
    data = json.load(stream)
if not isinstance(data, list):
    raise SystemExit("GitHub returned a non-list repository response")
for repo in data:
    name = repo.get("name")
    if not isinstance(name, str) or not name:
        raise SystemExit("GitHub returned a repository without a valid name")
    print(name)
PY
  then
    rm -f "$response_file"
    echo "ERROR: malformed GitHub inventory on page $page." >&2
    exit 1
  fi
  count="$(python3 - "$response_file" <<'PY'
import json, sys
with open(sys.argv[1], encoding="utf-8") as stream:
    print(len(json.load(stream)))
PY
)"
  rm -f "$response_file"
  [[ "$count" -lt 100 ]] && break
  page=$((page + 1))
done

sort -u -o "$EXISTING" "$EXISTING"
comm -23 "$EXPECTED" "$EXISTING" > "$MISSING"
ARCH_REPO_PATTERN='^(amd64|arm64|armhf|riscv64|s390x|armel|ppc64el|mips64el|loong64|i686)-|^(debian|devuan|ubuntu)(-(linux|cd))?-(amd64|arm64|armhf|riscv64|s390x|armel|ppc64el|mips64el|loong64|i686)'
{ grep -E "$ARCH_REPO_PATTERN" "$EXISTING" || true; } | comm -13 "$EXPECTED" - > "$UNEXPECTED"
echo "Existing repos: $(wc -l < "$EXISTING")"
echo "Missing repos: $(wc -l < "$MISSING")"
echo "Unexpected repos: $(wc -l < "$UNEXPECTED")"

echo ""
echo "=== Missing by architecture ==="
for arch in amd64 arm64 armhf riscv64 s390x armel ppc64el mips64el loong64 i686; do
  count="$(grep -cE "^(${arch}-|debian-${arch}|devuan-${arch}|ubuntu-${arch}|debian-linux-${arch}|devuan-linux-${arch}|ubuntu-linux-${arch}|debian-cd-${arch}|devuan-cd-${arch}|ubuntu-cd-${arch})" "$MISSING" || true)"
  echo "  ${arch}: ${count} missing"
done
echo "Missing list: $MISSING"
echo "Unexpected list: $UNEXPECTED"
echo "Done: $(date -u)"
