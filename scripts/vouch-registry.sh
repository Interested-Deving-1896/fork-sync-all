# ── Add entry ─────────────────────────────────────────────────────────────────

registry_add_entry() {
    local yaml_fragment="$1"
    local handle
    handle=$(printf '%s\n' "$yaml_fragment" | python3 -c "import yaml,sys; d=yaml.safe_load(sys.stdin); print(d.get('handle','') if isinstance(d,dict) else '')")

    if [[ -z "$handle" ]]; then
        warn "Cannot add entry: no handle found in YAML"
        return 1
    fi

    if registry_check_exists "$handle" 2>/dev/null; then
        warn "Entry already exists for handle: ${handle}"
        return 1
    fi

    if [[ "${DRY_RUN}" == "true" ]]; then
        dry "Would add entry for: ${handle}"
        printf '%s\n' "$yaml_fragment" >&2
        return 0
    fi

    # Treat generated YAML as data. Never splice it into Python source.
    local entry_file
    entry_file=$(mktemp)
    local cleanup_entry_file=0
    trap 'rm -f "$entry_file"' RETURN
    printf '%s\n' "$yaml_fragment" > "$entry_file"

    python3 - "${REGISTRY_FILE}" "$entry_file" <<'PYEOF'
import sys
import yaml

registry_file, entry_file = sys.argv[1:3]
with open(registry_file, encoding="utf-8") as stream:
    content = stream.read()
with open(entry_file, encoding="utf-8") as stream:
    new_entry = yaml.safe_load(stream)

if not isinstance(new_entry, dict) or not new_entry.get("handle"):
    raise SystemExit("ERROR: registry entry must be a mapping with a handle")

marker = "\n# ── Platform API Hub"
if marker not in content:
    raise SystemExit("ERROR: Could not find registry insertion point")

insert_pos = content.index(marker)
new_block = yaml.safe_dump([new_entry], default_flow_style=False,
                           allow_unicode=True, sort_keys=False, indent=2)
indented = "\n".join("  " + line if line else "" for line in new_block.splitlines())
content = content[:insert_pos] + "\n" + indented + "\n" + content[insert_pos:]
with open(registry_file, "w", encoding="utf-8") as stream:
    stream.write(content)
print(f"Added entry: {new_entry.get('handle')}")
PYEOF
    info "Added entry for: ${handle}"
}
