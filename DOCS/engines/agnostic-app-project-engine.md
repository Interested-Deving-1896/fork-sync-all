# Agnostic Application Project Engine — FSA adapter

## Purpose

FSA is the source-control, provenance, validation and promotion control plane for the shared Agnostic Application Project Engine. It coordinates registered upstream imports and the BDFS/KPort consumers without duplicating their build or package logic.

## ProjectCenter registration

Initial source: [Interested-Deving-1896/apps-projectcenter](https://github.com/Interested-Deving-1896/apps-projectcenter), branch `master`. The project is GNUstep ProjectCenter (IDE), not a generic app-store catalogue. Its source includes Objective-C, GNUmakefiles, Framework and Modules subprojects, and project/editor/parser/debugger modules. The upstream `COPYING` states GPL-3.0.

## FSA responsibilities

- Register the upstream repository, canonical branch, immutable commit pin, license metadata and source inventory.
- Track upstream changes and produce update proposals; never move pins silently.
- Keep upstream source, consumer overlays and generated artifacts in separate namespaces.
- Validate manifest schema, source pin, license files, patch provenance and generated-file policy.
- Trigger BDFS build/validation and KPort package-generation/test workflows through explicit, least-privilege dispatch contracts.
- Collect build attestations, test results, artifact hashes and package metadata.
- Promote only validated artifacts; live repository publication and mirror propagation remain separate gated operations.
- Detect repeated workflow dispatches and stop loops using idempotency keys and bounded retry budgets.

## Event and artifact contract

Events should carry repository identity, immutable source SHA, manifest schema version, adapter version, target platform/architecture, build-environment digest and correlation/idempotency ID. Artifacts must carry source and build provenance; consumers reject missing or mismatched provenance. Secrets are never passed to untrusted pull-request code. Pull-request validation runs read-only and does not dispatch privileged workflows.

## Shared schema

The canonical project manifest schema is `schemas/agnostic-app-project/v1/project.schema.json`. BDFS owns build-environment execution and artifact attestation; KPort owns package recipes, dependency closure and repository metadata; FSA owns upstream registration, workflow orchestration and promotion governance. No component may bypass another component's validation boundary.

## Trust, dispatch and promotion gates

A pinned commit is an immutable locator, not proof of authorship or integrity.
The current ProjectCenter upstream pin is recorded as unsigned and must remain
labelled unsigned until independently verified; do not silently upgrade its
trust status. FSA must validate the exact source repository, full commit SHA,
license inventory, manifest digest and BDFS attestation before any downstream
dispatch is eligible.

Pull-request events may run only read-only contract validation. Never expose
source-registration, repository-write, signing, publication or mirror
credentials to PR code. A privileged dispatch must originate from a trusted
default-branch workflow after policy checks, use a bounded idempotency key and
retry budget, and pass only immutable identifiers—not executable commands.
Promotion, live source registration, package publication and mirror
propagation each require their own explicit approval gate.

The BDFS privileged Incus container profile is not an acceptable sandbox for
untrusted upstream builds. FSA must require evidence of a disposable VM
backend and its guest/policy digest before marking a build stage eligible.
Until that evidence exists, keep the source registry proposal-only and stop
the pipeline at validation/plan-only stages.


## Host capability evidence admission

BDFS now defines a versioned structural evidence contract at
`schemas/agnostic-app-project/v1/incus-host-capability-evidence.schema.json`.
Its offline validator intentionally reports host identity and signature as
unverified and always returns `build_eligible: false`. A fixture or a
structurally valid report is not proof of a real Incus host.

FSA must require a separately authenticated host-broker report and a
cryptographically verified BDFS build attestation binding the immutable
source SHA, manifest digest, adapter/toolchain, guest image and isolation
policy digests, target architecture, artifact hashes, and cleanup result.
The verifier must distinguish observed host state from caller declarations.
Until those trusted components exist and have been exercised on a dedicated
host, the source remains proposal-only and no privileged dispatch is eligible.
