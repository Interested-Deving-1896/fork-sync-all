#!/usr/bin/env bash
# Verify both launchers pass complete PATH/SCRIPT pairs to shell2http.
# A local stub captures argv; no network listener or provider credentials are used.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

mkdir -p "$tmp/bin"
cat > "$tmp/bin/shell2http" <<'STUB_EOF'
#!/usr/bin/env bash
printf '%s\n' "$@" > "$SHELL2HTTP_ARGS_FILE"
STUB_EOF
chmod +x "$tmp/bin/shell2http"
export PATH="$tmp/bin:$PATH"

assert_shell2http_argv() {
  local label="$1"
  local args_file="$2"
  local -a args=()
  mapfile -t args < "$args_file"

  if (( ${#args[@]} < 6 )); then
    echo "ERROR: $label supplied too few arguments: ${#args[@]}" >&2
    exit 1
  fi
  if [[ "${args[0]}" != "-host" || "${args[2]}" != "-port" ]]; then
    echo "ERROR: $label server options are malformed" >&2
    printf '%s\n' "${args[@]}" >&2
    exit 1
  fi
  if [[ " ${args[*]} " == *" -log "* ]]; then
    echo "ERROR: $label passed shell2http -log without a filename" >&2
    exit 1
  fi

  local route_arg_count=$(( ${#args[@]} - 4 ))
  if (( route_arg_count < 2 || route_arg_count % 2 != 0 )); then
    echo "ERROR: $label did not preserve complete route pairs" >&2
    printf '%s\n' "${args[@]}" >&2
    exit 1
  fi

  local i
  for ((i = 4; i < ${#args[@]}; i += 2)); do
    if [[ "${args[$i]}" != /* || "${args[$((i + 1))]}" != "bash "* ]]; then
      echo "ERROR: $label route pair at index $i is malformed" >&2
      printf '%s\n' "${args[@]}" >&2
      exit 1
    fi
  done
}

uaa_args="$tmp/uaa-args"
(
  cd "$ROOT/fsa-api/uaa"
  SHELL2HTTP_ARGS_FILE="$uaa_args" UAA_HOST=127.0.0.1 UAA_PORT=18081 UAA_LOG=debug \
    bash server/start.sh
)
assert_shell2http_argv "UAA" "$uaa_args"

fsa_args="$tmp/fsa-args"
(
  cd "$ROOT"
  SHELL2HTTP_ARGS_FILE="$fsa_args" GH_TOKEN=offline-test-placeholder \
    FSA_HOST=127.0.0.1 FSA_PORT=18082 FSA_LOG=debug \
    bash fsa-api/server/fsa-start.sh
)
assert_shell2http_argv "FSA" "$fsa_args"

echo "UAA/FSA shell2http argument wiring: ok"
