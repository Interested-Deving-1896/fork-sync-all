# Migration, evidence provenance, and threat model

## Existing implementation audit

| Asset | Observed behavior | Migration boundary |
|---|---|---|
| `config/repo-settings.yml` | YAML defaults, repository overrides and skip list; feature booleans, merge settings, description/homepage, topics, vulnerability alerts and automated security fixes | Preserve as legacy desired-state source. Convert only explicit fields and retain source revision/provenance. |
| `scripts/manage-repo-settings.sh` | GitHub-specific; requires `GH_TOKEN` and `GITHUB_OWNER`; check/apply modes; `REPOS` overrides normal manifest scope; PATCH/PUT/DELETE endpoints | Existing writer, not the new engine. Do not invoke, modify or broaden it under this authorization. |
| `.github/workflows/manage-repo-settings.yml` | Weekly schedule and manual check/apply; workflow permission says `contents: read`, but a PAT-like `SYNC_TOKEN` is injected | Leave unchanged. Workflow permissions do not prove injected token scope. |

### Gaps found

1. The shell comparator skips `vulnerability_alerts` and `automated_security_fixes`, but apply mode still issues PUT/DELETE calls for them. Check mode therefore misses drift for settings apply mode may change.
2. The script increments `applied` and prints success after attempts even when one or more API operations failed; the error counter is separate and per-repository success can be overstated.
3. `REPOS` overrides the reviewed live-chain manifest scope and the name filter. Future plans must bind immutable target IDs and explicit allowlists.
4. Topics are replaced as a whole collection, not incrementally updated.
5. The workflow permits manually selecting apply; the script independently accepts `MODE=apply`. The new implementation intentionally has no apply mode.
6. Security feature endpoints have distinct provider semantics and permissions and cannot be treated as ordinary repository PATCH fields.
7. Omitted, inherited, inaccessible and write-only values are not sufficiently distinct in the legacy model.

## Proposed migration

1. Inventory legacy fields with source revision and target identity; do not fetch live state in this offline phase.
2. Map each field to provider-native IDs/scopes and document unsupported or non-equivalent settings.
3. Build explicit v1 desired profiles; never infer unset from omission.
4. Validate synthetic observations and compare providers only where capability evidence proves semantic equivalence.
5. Submit the engine manifest and workflow ownership proposals to #1168/#1175; remain pending/unbound until accepted.
6. Any future provider client, live observation, workflow migration or writer requires separate #1011 authorization and #1240 integration review.

## Evidence and threat model

Threats include target substitution, path reuse, namespace rename, stale/partial observations, false cross-provider equivalence, secret leakage, fixture/profile injection, nondeterministic output, and plans being mistaken for authorization.

Mitigations: five-part immutable target identity; explicit capability and observation states; freshness and pagination completeness; canonical JSON SHA-256 digests; stable sorted output; write-only redaction; plans permanently marked plan-only and unauthorized; no network, credentials, shell invocation, dispatch, or writer surface.

Digests provide integrity of representation, not authenticity. This slice does not prove API coverage, effective token permissions, branch/ruleset policy, provider behavior, or source authenticity. Independent review and #1168/#1175 decisions remain outstanding.
