# Git-Source-To-Rust and Rust-Git-Source

## Position in the pipeline

`Git-Source-To-Rust` is strictly downstream of FSA Git-Source and the completed FSA **Full Chain Flush**. It must not transform or release a source merely because Git-Source acquisition succeeded.

The gate consumes:
1. An eligible `fsa-git-repository-release-v1` manifest from the Agnostic Git Repository Verified Release Build Engine.
2. A Full Chain Flush attestation for the same immutable source revision.
3. A project-specific Rust adapter build attestation for that revision.
4. A trusted verifier statement covering the combined evidence.

## Full Chain Flush is mandatory

The FSA Full Chain Flush workflow now emits a machine-readable run artifact only when its required phase jobs and finalization succeed. That artifact is explicitly bound to the FSA repository identity and the exact FSA workflow commit (`github.sha`). The accepted flush must be the `Full Chain Flush` workflow, conclude `success`, use `live` execution mode (not plan or rehearsal), attest a complete phase inventory, and report success for every required workflow phase: source, content, README finish, enrichment, source mirror, mirror, GitLab mirror, reconcile, post-reconcile, publish, deploy, and finalize. The attestation is scoped to the FSA repository commit that triggered the flush; it does not prove that every arbitrary downstream repository ran its own Full Chain Flush. The source revision and canonical repository identity must both exactly match the Git-Source release.

A rehearsal or cheap plan is useful for validation but is not evidence that the operational Full Chain Flush completed. Missing, skipped, cancelled, failed, incomplete, or revision-mismatched stages block conversion.

## Git-Source-To-Rust

Arbitrary source repositories cannot be semantics-preservingly translated into Rust by a generic converter. Each project therefore needs a named, project-specific adapter. The adapter must produce a locked, network-disabled Rust build with a recorded toolchain, target, Cargo.lock SHA-256, and artifact SHA-256. This verifier consumes that attestation; it does not execute repository build scripts or perform the conversion itself.

## Rust-Git-Source output

A deterministic `fsa-rust-git-source-v1` manifest binds repository identity, source revision, upstream source-release ID, source bundle digest, Full Chain Flush run and phase evidence, Rust adapter/build identity, Cargo.lock and artifact digests, and trusted verifier statement. The output is eligible for the BDFS Rust Git-Source contract only when every gate passes.

## Safety and current implementation boundary

This implementation is an offline evidence verifier and manifest planner. It does not dispatch Full Chain Flush, run a build, fetch source, execute repository code, publish artifacts, write GitHub/GitLab providers, mutate BDFS, merge, or deploy. It does not itself cryptographically verify signatures; trusted verifier evidence and signer policy remain upstream requirements. Any future writer or publisher remains subject to #1011 and fresh operation-specific authorization.
