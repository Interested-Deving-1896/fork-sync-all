#!/usr/bin/env bash
# server/deploy-cgi.sh — deploy filtered adapter routes as Apache CGI endpoints
#
# Usage: ./server/deploy-cgi.sh [CGI_DIR] [ROUTES_FILE] [SCRIPT_ROOT]
# ROUTES_FILE should be the merged/toggle-filtered manifest produced by start.sh.

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UAA_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
source "$UAA_ROOT/lib/log.sh"

CGI_DIR="${1:-/usr/lib/cgi-bin/uaa}"
ROUTES_FILE="${2:-$UAA_ROOT/config/routes.yml}"
SCRIPT_ROOT="${3:-$UAA_ROOT}"
[[ -f "$ROUTES_FILE" ]] || { error "routes file not found: $ROUTES_FILE"; exit 1; }

# Validate the entire route set before creating directories, changing script
# permissions, or replacing any CGI links. Duplicate default basenames used to
# overwrite earlier symlinks silently.
python3 - "$ROUTES_FILE" "$CGI_DIR" "$SCRIPT_ROOT" << 'PYEOF'
import yaml, sys, os, stat

routes_file, cgi_dir, script_root = sys.argv[1:]
root_real = os.path.realpath(script_root)
with open(routes_file, encoding="utf-8") as stream:
    config = yaml.safe_load(stream)
if not isinstance(config, dict) or not isinstance(config.get("routes"), list):
    print("[error] expected a mapping with a routes list", file=sys.stderr)
    sys.exit(2)
if not config["routes"]:
    print("[error] refusing CGI deployment with an empty routes list", file=sys.stderr)
    sys.exit(2)

prepared = []
errors = []
seen_names = {}
for index, route in enumerate(config["routes"]):
    if not isinstance(route, dict):
        errors.append(f"routes[{index}] is not a mapping")
        continue
    script_rel = route.get("script")
    if not isinstance(script_rel, str) or not script_rel:
        errors.append(f"routes[{index}] has no valid script path")
        continue
    if os.path.isabs(script_rel):
        errors.append(f"routes[{index}] script path must be relative to SCRIPT_ROOT: {script_rel}")
        continue
    script_abs = os.path.realpath(os.path.join(root_real, script_rel))
    try:
        inside_root = os.path.commonpath([root_real, script_abs]) == root_real
    except ValueError:
        inside_root = False
    if not inside_root:
        errors.append(f"routes[{index}] script escapes SCRIPT_ROOT: {script_rel}")
        continue
    if not os.path.isfile(script_abs):
        errors.append(f"routes[{index}] script not found: {script_rel}")
        continue

    cgi_name = route.get("cgi_name") or os.path.basename(script_abs)
    if (
        not isinstance(cgi_name, str)
        or not cgi_name
        or cgi_name in {".", ".."}
        or os.path.basename(cgi_name) != cgi_name
    ):
        errors.append(f"routes[{index}] has invalid cgi_name: {cgi_name!r}")
        continue
    if cgi_name in seen_names:
        errors.append(
            f"cgi_name collision {cgi_name!r}: routes[{seen_names[cgi_name]}] and routes[{index}]"
        )
        continue
    seen_names[cgi_name] = index
    prepared.append((script_rel, script_abs, cgi_name))

if errors:
    for error in errors:
        print(f"[error] {error}", file=sys.stderr)
    print(f"[error] refusing CGI deployment; {len(errors)} validation error(s)", file=sys.stderr)
    sys.exit(2)

os.makedirs(cgi_dir, exist_ok=True)
for script_rel, script_abs, cgi_name in prepared:
    st = os.stat(script_abs)
    os.chmod(script_abs, st.st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    link = os.path.join(cgi_dir, cgi_name)
    if os.path.lexists(link):
        os.remove(link)
    os.symlink(script_abs, link)
    print(f"  linked {script_rel} -> {link}")
PYEOF

info "CGI deployment complete: $CGI_DIR"
