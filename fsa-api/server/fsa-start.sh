#!/usr/bin/env bash
# fsa-api/server/fsa-start.sh — FSA API server
#
# Merges UAA base routes (fsa-api/uaa/config/routes.yml) with FSA-specific
# routes (fsa-api/config/fsa-routes.yml), applies toggle filtering, then
# delegates to the UAA backend (shell2http | cgi | webhook).
#
# Usage:
#   ./fsa-api/server/fsa-start.sh [--port PORT] [--host HOST] [--backend BACKEND]
#   FSA_PORT=9090 ./fsa-api/server/fsa-start.sh
#
# Environment:
#   FSA_PORT     — listen port (default: 8090)
#   FSA_HOST     — listen host (default: 127.0.0.1; loopback only)
#   FSA_BACKEND  — http backend: shell2http | cgi | webhook (default: shell2http)
#   FSA_LOG      — log level: debug | info | warn (default: info)
#   FSA_AUTH     — reserved bearer token; route-level enforcement is not yet verified
#   GH_TOKEN     — GitHub token for FSA adapter calls (required)
#   FSA_ORG      — GitHub org (default: Interested-Deving-1896)
#   FSA_REPO     — control-plane repo (default: fork-sync-all)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FSA_API_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
UAA_ROOT="$FSA_API_ROOT/uaa"

FSA_PORT="${FSA_PORT:-8090}"
FSA_HOST="${FSA_HOST:-127.0.0.1}"
FSA_BACKEND="${FSA_BACKEND:-shell2http}"
FSA_LOG="${FSA_LOG:-info}"
FSA_ORG="${FSA_ORG:-Interested-Deving-1896}"
FSA_REPO="${FSA_REPO:-fork-sync-all}"
FSA_CONSUMER_CFG="$FSA_API_ROOT/config/fsa-consumer.yml"

# Keep the host guard independent of the UAA snapshot: it must run even when
# the vendored UAA runtime is incomplete or unavailable.
source "$SCRIPT_DIR/host-guard.sh"

# ── Argument parsing ──────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
  case "$1" in
    --port)    FSA_PORT="$2";    shift 2 ;;
    --host)    FSA_HOST="$2";    shift 2 ;;
    --backend) FSA_BACKEND="$2"; shift 2 ;;
    --log)     FSA_LOG="$2";     shift 2 ;;
    --help|-h)
      grep '^#' "$0" | sed 's/^# \?//'
      exit 0
      ;;
    *) printf 'WARN: unknown argument: %s\\n' "$1" >&2; shift ;;
  esac
done

# Until route authentication is enforced and verified for every backend,
# the FSA API must remain loopback-only. This is an HTTP-server boundary;
# direct local CLI invocation is unaffected.
fsa_validate_host "$FSA_HOST" || exit 1

# Source UAA libs only after the host has passed the independent safety guard.
source "$UAA_ROOT/lib/log.sh"
source "$UAA_ROOT/lib/shared.sh"
source "$UAA_ROOT/lib/routes.sh"

export FSA_PORT FSA_HOST FSA_LOG FSA_ORG FSA_REPO FSA_API_ROOT UAA_ROOT

# Wire shared.sh toggle system for UAA adapters served by FSA
export UAA_TOGGLES_FILE="$FSA_API_ROOT/config/fsa-toggles.yml"

# Consumer brand/prefix — read from fsa-consumer.yml if enabled
if [[ -f "$FSA_CONSUMER_CFG" ]] 2>/dev/null; then
  _consumer_enabled=$(python3 -c "
import yaml
with open('$FSA_API_ROOT/config/fsa-consumer.yml') as f:
    c = yaml.safe_load(f) or {}
print(str(c.get('consumer',{}).get('enabled', False)).lower())
" 2>/dev/null || echo "false")
  if [[ "$_consumer_enabled" == "true" ]]; then
    CONSUMER_BRAND=$(python3 -c "
import yaml
with open('$FSA_API_ROOT/config/fsa-consumer.yml') as f:
    c = yaml.safe_load(f) or {}
print(c.get('consumer',{}).get('brand',''))
" 2>/dev/null)
    CONSUMER_PREFIX=$(python3 -c "
import yaml
with open('$FSA_API_ROOT/config/fsa-consumer.yml') as f:
    c = yaml.safe_load(f) or {}
print(c.get('consumer',{}).get('api_prefix',''))
" 2>/dev/null)
    export CONSUMER_BRAND CONSUMER_PREFIX
  fi
fi
# UAA libs use REPO_ROOT; point it at the FSA API root so relative script
# paths in fsa-routes.yml resolve correctly.
export REPO_ROOT="$FSA_API_ROOT"

# ── Validate required env ─────────────────────────────────────────────────────
if [[ -z "${GH_TOKEN:-}" ]]; then
  error "GH_TOKEN is required for FSA adapter calls"
  exit 1
fi

# ── Merge route manifests ─────────────────────────────────────────────────────
UAA_ROUTES="$UAA_ROOT/config/routes.yml"
FSA_ROUTES="$FSA_API_ROOT/config/fsa-routes.yml"
FSA_TOGGLES="$FSA_API_ROOT/config/fsa-toggles.yml"
MERGED_ROUTES="/tmp/fsa-merged-routes-$$.yml"

[[ -f "$UAA_ROUTES" ]] || { error "UAA routes not found: $UAA_ROUTES"; exit 1; }
[[ -f "$FSA_ROUTES" ]] || { error "FSA routes not found: $FSA_ROUTES"; exit 1; }
[[ -f "$FSA_TOGGLES" ]] || { error "FSA toggles not found: $FSA_TOGGLES"; exit 1; }

python3 - "$UAA_ROUTES" "$FSA_ROUTES" "$FSA_TOGGLES" "$FSA_CONSUMER_CFG" "$MERGED_ROUTES" "$FSA_API_ROOT" << 'PYEOF'
import yaml, sys, os

uaa_file, fsa_file, toggles_file, consumer_cfg_file, out_file, fsa_root = sys.argv[1:]

def load_mapping(path, label):
    with open(path, encoding='utf-8') as stream:
        value = yaml.safe_load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a YAML mapping: {path}")
    return value

def load_routes(config, path, label):
    routes = config.get('routes')
    if not isinstance(routes, list):
        raise ValueError(f"{label} routes must be a YAML list: {path}")
    for index, route in enumerate(routes):
        if not isinstance(route, dict):
            raise ValueError(f"{label} routes[{index}] must be a YAML mapping: {path}")
    return routes

uaa_cfg = load_mapping(uaa_file, "UAA route manifest")
fsa_cfg = load_mapping(fsa_file, "FSA route manifest")
tgl_cfg = load_mapping(toggles_file, "FSA toggle manifest")

toggles = tgl_cfg.get('toggles', {}) or {}
if not isinstance(toggles, dict):
    raise ValueError(f"FSA toggles must be a YAML mapping: {toggles_file}")
uaa_routes = load_routes(uaa_cfg, uaa_file, "UAA")
# UAA scripts are relative to fsa-api/uaa in the standalone UAA server.
# The merged FSA server uses fsa-api/ as its common backend script root, so
# prefix UAA-relative paths exactly once before combining the route sets.
normalized_uaa_routes = []
for route in uaa_routes:
    item = dict(route)
    script = item.get('script')
    if isinstance(script, str) and script and not os.path.isabs(script):
        item['script'] = os.path.join('uaa', script)
    normalized_uaa_routes.append(item)
uaa_routes = normalized_uaa_routes
fsa_routes = load_routes(fsa_cfg, fsa_file, "FSA")

def filter_by_toggles(routes, toggles, label):
    active = []
    for route in routes:
        toggle_name = route.get('toggle')
        if toggle_name:
            t = toggles.get(toggle_name, {})
            if not t.get('enabled', True):
                print(f"[fsa-start] toggle '{toggle_name}' disabled — skipping {route.get('path')} ({label})", file=sys.stderr)
                continue
        active.append(route)
    return active

active_fsa = filter_by_toggles(fsa_routes, toggles, 'fsa')

# ── Consumer layer ────────────────────────────────────────────────────────────
consumer_routes = []
consumer_brand = None
consumer_prefix = None

if os.path.isfile(consumer_cfg_file):
    consumer_cfg = load_mapping(consumer_cfg_file, "consumer config")
    consumer = consumer_cfg.get('consumer', {}) or {}
    if not isinstance(consumer, dict):
        raise ValueError(f"consumer config must be a YAML mapping: {consumer_cfg_file}")

    if consumer.get('enabled', False) and consumer.get('serve_alongside_fsa', True):
        consumer_brand  = consumer.get('brand', 'Consumer')
        consumer_prefix = consumer.get('api_prefix', 'consumer')
        c_routes_file   = consumer.get('routes_file', '')
        c_toggles_file  = consumer.get('toggles_file', '')

        # Resolve relative to repo root (parent of fsa_root)
        repo_root = os.path.dirname(fsa_root)

        if c_routes_file:
            c_routes_abs = os.path.join(repo_root, c_routes_file)
            if os.path.isfile(c_routes_abs):
                c_cfg = load_mapping(c_routes_abs, "consumer route manifest")
                c_routes_raw = load_routes(c_cfg, c_routes_abs, "consumer")

                c_toggles = {}
                if c_toggles_file:
                    c_toggles_abs = os.path.join(repo_root, c_toggles_file)
                    if os.path.isfile(c_toggles_abs):
                        c_tgl = load_mapping(c_toggles_abs, "consumer toggle manifest")
                        c_toggles = c_tgl.get('toggles', {}) or {}
                        if not isinstance(c_toggles, dict):
                            raise ValueError(f"consumer toggles must be a YAML mapping: {c_toggles_abs}")

                consumer_routes = filter_by_toggles(c_routes_raw, c_toggles, consumer_brand)
                print(f"[fsa-start] consumer '{consumer_brand}' ({consumer_prefix}): {len(consumer_routes)} routes", file=sys.stderr)
            else:
                print(f"[fsa-start] consumer routes file not found: {c_routes_abs}", file=sys.stderr)
        else:
            print(f"[fsa-start] consumer.enabled=true but no routes_file set", file=sys.stderr)

all_routes = uaa_routes + active_fsa + consumer_routes
merged = {'routes': all_routes}
with open(out_file, 'w') as f:
    yaml.dump(merged, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

total = len(all_routes)
consumer_note = f" + {len(consumer_routes)} {consumer_brand}" if consumer_routes else ""
print(f"[fsa-start] merged {len(uaa_routes)} UAA + {len(active_fsa)} FSA{consumer_note} routes ({total} total)", file=sys.stderr)
PYEOF

trap 'rm -f "$MERGED_ROUTES"' EXIT

info "FSA API server starting"
info "  backend : $FSA_BACKEND"
info "  listen  : $FSA_HOST:$FSA_PORT"
info "  org     : $FSA_ORG / $FSA_REPO"
info "  root    : $FSA_API_ROOT"

# ── Backend dispatch ──────────────────────────────────────────────────────────
case "$FSA_BACKEND" in
  shell2http)
    if ! command -v shell2http &>/dev/null; then
      error "shell2http not found. Install: go install github.com/msoap/shell2http@latest"
      exit 1
    fi
    mapfile -t ROUTE_ARGS < <(routes_to_shell2http_args "$MERGED_ROUTES")
    info "registering ${#ROUTE_ARGS[@]} route arg(s)"
    exec shell2http \
      -host "$FSA_HOST" \
      -port "$FSA_PORT" \
      -log \
      "${ROUTE_ARGS[@]}"
    ;;

  cgi)
    CGI_DIR="${CGI_DIR:-/usr/lib/cgi-bin/fsa}"
    info "deploying CGI scripts to $CGI_DIR"
    "$UAA_ROOT/server/deploy-cgi.sh" "$CGI_DIR" "$MERGED_ROUTES" "$FSA_API_ROOT"
    info "CGI deployed. Configure Apache to serve $CGI_DIR on port $FSA_PORT."
    ;;

  webhook)
    if ! command -v webhook &>/dev/null; then
      error "webhook not found. Install: go install github.com/adnanh/webhook@latest"
      exit 1
    fi
    HOOKS_FILE="/tmp/fsa-hooks-$$.json"
    trap 'rm -f "$MERGED_ROUTES" "$HOOKS_FILE"' EXIT
    routes_to_hooks_json "$MERGED_ROUTES" > "$HOOKS_FILE"
    exec webhook \
      -hooks "$HOOKS_FILE" \
      -port "$FSA_PORT" \
      -ip "$FSA_HOST" \
      -verbose
    ;;

  *)
    error "unknown backend: $FSA_BACKEND (valid: shell2http | cgi | webhook)"
    exit 1
    ;;
esac
