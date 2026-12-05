# Qt 7 / KDE 7 / KDE Frameworks 7 alpha and staging lane

This is an experimental forward-compatibility lane owned by FSA and backed by KPort. It is deliberately separate from the Qt 5/KF5 legacy and Qt 6/KF6 current lanes in the KDE Frameworks Lifecycle Engine.

## Availability is discovered, never assumed

The engine must not infer that Qt 7, KDE 7 or KF7 has shipped, has an alpha, or has an official release date. It records upstream availability per project as one of: unknown, absent, development snapshot, alpha, beta, release candidate or stable. Qt, Frameworks and Plasma are independently versioned inputs to a compatibility graph; matching major numbers do not prove compatibility.

Only real upstream refs may be selected. Every run pins immutable refs and records source digests, integrity results, dependency locks and toolchain/recipe digests. Missing prereleases remain an explicit absent/unknown state; the engine must never synthesize versions, tags or dates.

## Isolation and lifecycle

The experimental lane has separate recipes, caches, build outputs and staging repositories. It cannot replace Qt6/KF6 packages, contaminate stable repositories, or perform live upgrades. The initial manifest is design-only, plan-only and disabled.

Planned progression: read-only discovery → compatibility resolution → deterministic plan → fetch → isolated build/test → SBOM/provenance → quarantined staging → disposable qualification → separately approved promotion. Each stage is gated by evidence and the Global Authorization Gate where mutations occur.

## Ownership

- FSA: Origins, orchestration, policy, authorization, provenance/evidence normalization and promotion gates.
- KPort: KDE-native project metadata, dependency graph, recipes, build/package adapters and isolated staging implementation.
- BDFS: downstream artifact/filesystem staging and verification, not a duplicate package builder.
- KIM/Incus: disposable guest qualification and rollback evidence.

No upstream writes, signing-key access, production publication or deployment are permitted by this contract. Human review and separate authorization are required for promotion, publication and deployment.

## Current implementation boundary

This change adds a manifest, schema, validator, regression tests and read-only CI contract. It does not yet discover live upstream refs, build Qt/KDE packages, or stage real artifacts. Those require the KPort backend tracked in KPort issue #88 and must be implemented and tested before the lane can be enabled.


The initial manifest uses representative KDE Frameworks (`kcoreaddons`) and Plasma (`plasma-workspace`) Git repositories as pilot origins. They do not represent the full KF or Plasma module sets; complete qualification must enumerate the dependency graph rather than extrapolate from these probes.
