# FSA Layout Engine — Audit Remediation Notes

## Scope and architecture

The canonical layout contract is being established in the versioned
`config/fsa-layout.yml` manifest and `scripts/fsa-layout-engine.py`.
The read-only reconciliation planner in
`scripts/fsa-layout-reconciliation.py` inventories Git trees and produces
relationship-aware path-mapping plans. These are the correct foundations:
inspection and planning must not themselves grant permission to mutate
repositories.

The template propagation path remains a separate execution surface.
`scripts/sync-template.sh` consumes `config/template-manifest.yml` and
`config/template-consumers.yml`; those files are propagation configuration,
not the authoritative source of repository ownership.

## Four repository relationships

The relationship values describe a repository's relationship to FSA. They are
not aliases for template propagation tiers.

| Relationship | Meaning | Default mutation posture |
|---|---|---|
| `fsa_managed` | FSA is the declared owner/operator of the repository layout. | Only explicitly FSA-owned paths are eligible for a reviewed plan. |
| `fsa_mirrored` | The repository participates in an explicitly authorized mirror relationship. | Inspection by default; mirror propagation requires separate authorization and verification. |
| `fsa_imported` | The repository was imported from an upstream source and retains provenance/ownership constraints. | Inspection by default; upstream-owned content is not implicitly rewritten. |
| `fsa_template_consumer` | The repository selectively consumes FSA templates without transferring project ownership. | Only explicitly FSA-template-owned paths are eligible for a reviewed plan. |

The legacy template tiers `protected`, `managed`, and `delegated` remain
operational controls for propagation configuration. They must not be used to
infer one of the four relationships. A template consumer can contain
project-owned, FSA-template-owned, and delegated paths at the same time.

## Required reconciliation lifecycle

1. Resolve the repository relationship from authoritative, reviewed registry
   evidence; do not infer it from a repository name or template tier.
2. Validate the canonical layout manifest and relationship binding.
3. Inventory source and destination Git trees without following symlinks or
   traversing submodule gitlinks.
4. Build a deterministic plan with source/destination object identities,
   ownership decisions, exclusions, conflicts, and a stable digest.
5. Reject ambiguous ownership, unsafe paths, case-fold collisions, stale base
   tree identities, and unsupported provider capabilities.
6. For any future mutation implementation, create a dedicated branch and
   proposed commits, run validation, and open a draft PR/MR for independent
   review. Do not write directly to protected/default branches by default.
7. Verify the resulting tree and provenance independently after an approved
   merge. A successful API write response is not proof of complete
   reconciliation.

## Validator hardening

Template configuration validation is a separate but safety-critical input
boundary. The validator must fail closed when the manifest omits or empties
the `profiles` mapping, because `full` is the implicit default profile.
It must reject duplicate explicit YAML mapping keys so a later value cannot
silently replace an earlier ownership, exclusion, or routing decision.
YAML merge-key defaults may still be overridden explicitly according to YAML
merge semantics; duplicate explicit keys in the same mapping are rejected.

## Authorization and exclusions

The layout engine and reconciliation planner are evidence/planning components,
not authorization authorities. #1011 remains the source of mutation authority.
A plan may identify eligible paths but cannot grant permission to apply them.
Security protections, protected-target rules, ownership restrictions, and
global exclusions take precedence over profile or consumer include patterns.
Any exception must be explicit, narrowly scoped, auditable, and authorized.

## Remaining qualification work

- Bind the canonical relationship registry to registered imports, template
  consumers, mirror legs, and provider identities without conflating their
  different scopes.
- Add end-to-end fixtures for relationship resolution, manifest composition,
  provider capability checks, stale-tree rejection, and plan determinism.
- Add provider conformance tests for GitHub and GitLab, including rate limits,
  partial failures, retries, branch protection, and post-apply tree verification.
- Design an atomic or checkpointed apply protocol with safe recovery before
  enabling any migration writes.
- Keep imported repositories and mirrors read-only until their ownership and
  authorization bindings are independently verified.

This document records integration requirements; it does not enable propagation,
change provider configuration, or authorize repository mutation.
