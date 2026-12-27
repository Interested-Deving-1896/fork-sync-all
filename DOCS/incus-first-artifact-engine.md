# Incus-First Artifact Conversion Engine

## Purpose and target policy

The Incus-First Artifact Conversion Engine (IFACE, issue #1398) is the FSA normalization and planning layer for Docker, OCI, and LXD source artifacts. Incus is the canonical target runtime wherever the source semantics are supported.

This engine does not require Docker Engine or LXD as a runtime. OCI images are planned for Incus's native OCI remote and application-container support. A Dockerfile is a build recipe, not an OCI image; the engine therefore plans a daemonless OCI build input followed by Incus-native OCI consumption. It does not pretend that a Dockerfile can be losslessly converted into an Incus system-container image.

Compose is treated as a multi-service source model. Supported fields become explicit Incus instance, project, network, disk-device, proxy-device, environment, and dependency-order mappings. Incus does not provide automatic full Docker Compose parity; unsupported semantics are reported as losses/blockers.

LXD is accepted only as a migration source. Common, allowlisted config and root-disk/NIC device shapes can be mapped to Incus. Unknown, privileged, raw, or daemon-specific settings are not silently retained and never trigger an LXD runtime fallback.

## Initial implementation

- Engine: scripts/incus_artifact_engine.py
- Input schema: schemas/incus-artifact-input.schema.json
- Plan schema: schemas/incus-artifact-plan.schema.json
- Tests: tests/test_incus_artifact_engine.py

The CLI accepts a versioned JSON document. Structured Compose/LXD content may be supplied as a mapping or YAML text; YAML parsing uses safe_load. Output is deterministic and sorted by artifact ID.

## Classification

- planned: no known blocker in the current offline capability mapping
- converted_with_warnings: supported mappings exist, but external snapshot or capability evidence remains necessary
- unsupported: one or more source semantics cannot be verified or represented
- unsafe: embedded credentials or a prohibited capability is detected
- ambiguous / blocked: reserved for future evidence and authorization adapters

The top-level status is review_required if any artifact is not simply planned. Every plan records source identity, target Incus runtime, mappings, losses, warnings, required Incus capabilities, execution=none, and source_mutation=none.

## Security and rollout boundary

The implementation is offline only. It does not contact Docker, LXD, Incus, OCI registries, GitHub, GitLab, or any other service. It does not pull images, build artifacts, obtain credentials, alter hosts, write repositories, dispatch workflows, deploy instances, or delete source files.

Credential values must never be embedded in source documents. Future registry credentials must be secret references handled by the existing authorized credential boundary, not by this engine.

The existing scripts/docker-to-incus.sh and docker-to-incus workflow are not invoked or modified by this initial slice. The current script documents automatic commits and deletion of source Docker files; that behavior must be reconciled behind a reviewed inventory/plan and a separate cutover authorization before any bulk migration.

Future execution must consume the existing Incus Engine Subsystem (IES) and canonical FSA registry/authorization contracts. IFACE must not implement its own Incus daemon client, credential broker, authorization authority, or provider writer. Dry-run must dominate force and all other flags at every future execution boundary.

## Upstream capability context

Incus documents OCI registry support through OCI remotes and relies on skopeo for registry interactions. Incus's own OCI support is intended to run application containers natively, not to reproduce all Docker/Compose tooling. Therefore the engine separates registry consumption from building and orchestration conversion.

References:
- https://linuxcontainers.org/incus/docs/main/howto/images_remote/
- https://linuxcontainers.org/incus/docs/main/requirements/
- https://github.com/lxc/incus/issues/908
