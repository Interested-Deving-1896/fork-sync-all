# FSA read-only Ad-Hoc provider inventory collector

The first provider collection slice is deliberately an operator-invoked, read-only
Python utility. It supports GitHub organizations/users and GitLab groups/users
when the scope is supplied explicitly. It does not discover namespaces, fall
back between scope types, infer mirror relationships, or invoke any writer.

## Invocation

```sh
GH_TOKEN="$GH_TOKEN" python3 scripts/git_repo_adhoc_collect.py \
  --provider github --scope-kind organization --scope Interested-Deving-1896 --enable-provider-reads
GITLAB_TOKEN="$GITLAB_TOKEN" python3 scripts/git_repo_adhoc_collect.py \
  --provider gitlab --scope-kind group --scope openos-project/ops --enable-provider-reads
```

For self-managed forges, pass an explicit HTTPS API base with `--api-base`.
Use `--token-env` to select a different environment variable name. Tokens
are never accepted on the command line or emitted in output. The process only
issues authenticated GET requests. The `--enable-provider-reads` flag is mandatory; the collector library also defaults to denying provider reads. This is a per-invocation read-only opt-in, not Hub activation or permission for any writer.

The collector follows GitHub `Link` pagination and GitLab `X-Next-Page`
metadata, validates the GitHub next-link origin/path, detects page limits, and
preserves partial results as `inventory_state: incomplete` on errors. A
repository missing a stable provider ID, canonical URL, namespace, or default
branch also makes the result incomplete. Empty mirror-edge arrays are
intentional: counterpart identity and mirror relationships require independent
operator-reviewed evidence.

This collector is not wired to an HTTP route or scheduled workflow. FSA API
route authentication remains an unresolved prerequisite; keep the API
loopback-contained. Inventory output is an observation, not authorization to
mutate provider resources.
