#!/usr/bin/env bash
# Sync only explicitly shared UAAPI runtime paths into FSA consumer copies.
# This script never commits, pushes, creates PRs, or runs adapters.
set -euo pipefail
SOURCE_ROOT="${1:?usage: sync-uaapi-vendor.sh UPSTREAM_ROOT UPSTREAM_SHA [--dry-run]}"
UPSTREAM_SHA="${2:?missing immutable upstream SHA}"
MODE="${3:-apply}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ ! "$UPSTREAM_SHA" =~ ^[0-9a-f]{40}$ ]]; then
  echo "ERROR: upstream SHA must be a full 40-character lowercase commit ID" >&2
  exit 2
fi
SOURCE_ROOT="$(cd "$SOURCE_ROOT" && pwd)"
for required in adapters cli lib server config/api-registry.schema.json config/hooks.json config/routes.yml config/toggles.yml docs/adapter-authoring.md docs/api-composition.md scripts/compose_apis.py scripts/scaffold-consumer.sh scripts/uaa-merge-routes.py tests/test_compose_apis.py; do
  [[ -e "$SOURCE_ROOT/$required" && ! -L "$SOURCE_ROOT/$required" ]] || { echo "ERROR: upstream source missing or symlinked: $required" >&2; exit 2; }
done
DESTINATIONS=("vendor/unified-agnostic-api" "fsa-api/uaa")
DIRECTORIES=(adapters cli lib server)
FILES=(config/api-registry.schema.json config/hooks.json config/routes.yml config/toggles.yml docs/adapter-authoring.md docs/api-composition.md scripts/compose_apis.py scripts/scaffold-consumer.sh scripts/uaa-merge-routes.py tests/test_compose_apis.py)

for relative in "${DIRECTORIES[@]}"; do
  if [[ "$MODE" != "--dry-run" ]] && find "$SOURCE_ROOT/$relative" -type l -print -quit | grep -q .; then
    echo "ERROR: symlink found in upstream-owned path: $relative" >&2
    exit 2
  fi
done
for destination in "${DESTINATIONS[@]}"; do
  target="$ROOT/$destination"
  mkdir -p "$target"
  for relative in "${DIRECTORIES[@]}"; do
    if [[ "$MODE" == "--dry-run" ]]; then
      echo "Would replace shared directory $relative -> $destination/$relative"
    else
      rm -rf "$target/$relative"
      cp -a "$SOURCE_ROOT/$relative" "$target/$relative"
    fi
  done
  for relative in "${FILES[@]}"; do
    if [[ "$MODE" == "--dry-run" ]]; then
      echo "Would copy shared file $relative -> $destination/$relative"
    else
      mkdir -p "$target/$(dirname "$relative")"
      cp -p "$SOURCE_ROOT/$relative" "$target/$relative"
    fi
  done
done
if [[ "$MODE" == "--dry-run" ]]; then
  echo "Dry run complete; no files changed."
else
  sed -i -E "s/^  ref: .*/  ref: $UPSTREAM_SHA/" "$ROOT/fsa-api/config/uaapi-pin.yml"
  echo "Synchronized allowlisted UAAPI paths from $UPSTREAM_SHA."
fi
