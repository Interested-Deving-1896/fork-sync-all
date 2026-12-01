# Agnostic Architecture & Hardware PR/MR Engine

FSA issue: [#1297](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1297)

## Initial implementation slice

The versioned manifest schema is `schema/architecture-hardware-target-manifest.schema.json`.
The deterministic planner is `scripts/arch-hw-prmr-plan.py`.

This first slice is deliberately read-only. It validates a project-declared target
matrix and emits a plan tied to an exact source commit SHA. It does not call GitHub
or GitLab, inspect the current host, invoke a compiler, start QEMU/VMs, access a
device lab, build artifacts, or execute tests.

## Input contract

A manifest uses `schema_version: "1.0"` and contains:

- `project.id`: stable project identity;
- `source.repository` and a full hexadecimal `source.head_sha`;
- `targets[]`: explicit target IDs, declared architecture, OS, optional ABI/libc,
  build target/strategy, runtime requirement/strategy, requiredness, and optional
  hardware requirements.

Architecture aliases normalize for comparison while the original declaration
is retained in the plan. Unknown architectures remain visible as
`unsupported`; they are not silently dropped.

## Optional capability snapshot

A local JSON snapshot can be supplied with `--capabilities`. Its `targets[]`
entries must include `architecture`, `os`, `build_modes`, and
`runtime_modes`; optional `abi`, `runner_id`, and `hardware` fields refine
matching. The planner only marks a target `planned` when a snapshot entry
matches the declared build/runtime strategy and hardware requirements.
A capability snapshot is input evidence, not live hardware discovery; its
producer, timestamp, freshness, and attestation mechanism must be established
before CI execution is wired.

Without a capability snapshot, targets are `unresolved`. A target with
`runtime.strategy: "device_lab"` is always reported unavailable in this
read-only phase and requires a separately authorized adapter.

## Example

```sh
python3 scripts/arch-hw-prmr-plan.py path/to/architecture-targets.json
python3 scripts/arch-hw-prmr-plan.py path/to/architecture-targets.json \
  --capabilities path/to/runner-capabilities.json
```

The plan records whether each target is planned, unresolved, unavailable, or
unsupported. `execution_enabled` and each target's `execution_performed`
remain false. A plan is not evidence that a build or runtime test passed.

## Next integration gates

1. Review and harden the schema/normalization contract with representative BDFS,
   kernel, KPort, Android/AOSP, BSD and userspace fixtures.
2. Establish a trusted, freshness-bound runner capability attestation source.
3. Connect target plans to existing CI Required/PR Gate and queue policy without
   creating a second scheduler or required-check authority.
4. Add mocked GitHub PR/GitLab MR report adapters through the existing
   interoperability contract (#1223).
5. Add actual hosted-runner cross-build/emulation jobs only after each toolchain,
   test strategy, provenance and resource budget is verified.
6. Keep physical device-lab and privileged hardware work behind separate
   authorization, isolation and audit controls.

The canonical engine registry (#1168) and workflow bindings (#1175) remain the
registration/operations authorities. This engine must remain pending there until
the registry is implemented and exact-revision evidence supports promotion.
