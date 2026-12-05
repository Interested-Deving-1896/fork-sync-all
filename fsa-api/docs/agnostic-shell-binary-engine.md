# FSA Agnostic Shell Binary Engine

## Integration status

The FSA integration is deliberately **contract-only and disabled**. It vendors
the UAAPI version 1.0 JSON Schema and records the capability/authorization
boundary. No API route, CLI writer, workflow, builder, package installer,
artifact runner or provider operation is registered by this change.

UAAPI owns the provider-neutral contract and conformance rules. FSA owns
operational policy, toolchain selection, isolated build execution, artifact
storage and any future writer. The FSA Global Authorization Gate (#1011)
remains the sole authorization authority; this engine does not create a
parallel policy or bypass.

## Initial safe capability model

The initial contract accepts only `inspect`, `validate` and `plan`.
It describes a shell script by path, SHA-256 digest and interpreter, with
optional Linux ELF target and compiler provenance metadata. It does not read
the file, compile it, execute it, install it or access a provider.

Any future build implementation must first establish:
- pinned and auditable upstream source revisions and licenses;
- reproducible, pinned compiler/toolchain and dependency manifests;
- disposable isolated workspaces with resource limits and no network by default;
- explicit source/output paths and path traversal protections;
- script/interpreter/runtime dependency disclosure;
- output digest, provenance and SBOM evidence;
- no implicit execution, installation, deployment or upload;
- explicit operator authorization through #1011 and the owning writer.

## Reference project classification

- `shell2bin`, `binsh`, and `Convert-ShellScript-to-Binary`: shell wrapper/compiler references, subject to license and implementation review.
- `carapace-bin`: adjacent multi-shell command completion; not a script-to-binary compiler.
- `bincrypter`: classification/reference only. Its advertised evasion, in-memory and signature-morphing behavior is excluded.
- `bin2shellcode`, `bin2shellcode1`, `bin2shell`, and `bin2shell1`: binary-to-shellcode/payload conversion is excluded from engine operations.

Encryption or obfuscation is not a substitute for security. Do not embed credentials,
keys or passphrases in a generated binary.

## Contract

The vendored schema is `fsa-api/schema/agnostic-shell-binary.schema.json`.
The FSA declaration is `fsa-api/config/agnostic-shell-binary.yml`.
Both remain inert until a separately reviewed and authorized implementation exists.
