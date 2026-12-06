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


## Reference source and license screening (2026-12-05)

This is a metadata/README screening snapshot, not a full source-code security audit. Revisions are the observed default-branch HEADs on the date above. Recheck before any adoption.

| Repository | Screened revision | Declared license | Decision |
|---|---|---|---|
| [shell2bin](https://github.com/Interested-Deving-1896/shell2bin) | `4f19fec026fe4afd55b03902292b2c836bb354cd` | MIT | Primary packaging candidate for a later adapter review. Its documented wrapper writes the embedded script to a temporary file and invokes the script's shebang; runtime interpreter and temporary-file behavior must be explicit. XOR obfuscation is not confidentiality. |
| [carapace-bin](https://github.com/Interested-Deving-1896/carapace-bin) | `72ac1909e54d1699136ef929deb8b77353acd76a` | MIT | Optional adjacent shell-completion integration only; not a compiler or packaging backend. |
| [bincrypter](https://github.com/Interested-Deving-1896/bincrypter) | `c9ab2ab7663610c66d272e4d9d507dcb21201efc` | No license detected | Do not adopt or redistribute. README advertises AV/EDR evasion, signature morphing and in-memory operation; classification only. |
| [bin2shellcode](https://github.com/Interested-Deving-1896/bin2shellcode) | `f80fb699d324028da328609337d98b658a97bd1b` | MIT | Excluded: binary-to-shellcode/payload conversion is outside ASBE scope. |
| [bin2shellcode1](https://github.com/Interested-Deving-1896/bin2shellcode1) | `ed7fe1b5dc1ea64b129393dd098feab4f1e46589` | No license detected | Excluded: shellcode conversion and no declared license. |
| [binsh](https://github.com/Interested-Deving-1896/binsh) | `9d791f3d07b89318aba8359bd361bd26280912c1` | GPL-3.0 | Packaging reference only; its stated purpose includes script obfuscation/encryption and it requires a separate GPL compatibility and implementation review. |
| [bin2shell](https://github.com/Interested-Deving-1896/bin2shell) | `869a7be093b985245abba1c2dd4c2091de34206c` | MIT | Excluded: README describes payload/shellcode conversion. |
| [bin2shell1](https://github.com/Interested-Deving-1896/bin2shell1) | `e18e8596ffe3d6c01ea89fdfafc43a837cfcd811` | No license detected | Excluded: shellcode extraction/conversion and no declared license. |
| [Convert-ShellScript-to-Binary](https://github.com/Interested-Deving-1896/Convert-ShellScript-to-Binary) | `b6fee56b8f7b4bb9d6022f1effb75a700cf60c30` | GPL-2.0 | SHC packaging reference; interpreter remains a runtime dependency. Review GPL-2.0 obligations before copying or linking implementation code. |

No source code from these repositories is vendored by this change. License metadata alone does not establish that every file or dependency is correctly licensed. A future adapter must complete a file-level license/dependency review, pin its selected source revision, and document runtime behavior before implementation.


## Pinned shell2bin implementation review (2026-12-05)

A deeper read-only review was completed against
`shell2bin@4f19fec026fe4afd55b03902292b2c836bb354cd`, including
`src/shell2bin/core.py`, `builder.py`, `cli.py`, `pyproject.toml` and
the MIT license. This is a focused source review, not a full security audit.

Observed behavior and blockers for direct adoption:

- The builder reads the complete input script, generates C, and invokes the
  selected compiler through `subprocess.check_call`. The compiler and extra
  flags are caller-selectable; the reference does not pin or verify them.
- The generated launcher reconstructs the script in a temporary file under
  hard-coded `/tmp`, marks it executable, and invokes it through its shebang.
  The shell interpreter and any runtime commands remain external dependencies.
- The temporary script is deleted after the child exits, but it necessarily
  exists in plaintext while running. XOR is reversible obfuscation, not
  confidentiality or a security boundary.
- The output basename is interpolated into generated C source and the
  temporary-file template without C-string escaping or a strict identifier
  allowlist. This creates a source-generation injection/robustness risk for
  hostile output names.
- The builder does not establish a controlled output-root policy, compiler
  sandbox, resource limits, reproducible environment, network isolation,
  provenance record or SBOM. It accepts arbitrary additional compiler flags.
- The launcher uses a single `write()` call and treats a short write as fatal
  rather than completing a write loop. Cleanup on all abnormal process
  termination paths is not established.

Decision: **do not vendor or invoke this implementation as-is**. It remains a
candidate for design reference only. Any future FSA adapter should implement
a narrower, independently reviewed wrapper/build path with strict output-name
validation, safe temporary-directory handling, pinned compiler identity and
flags, isolated no-network build execution, resource limits, complete-write
handling, explicit runtime dependency metadata, artifact digest/provenance and
SBOM. Do not add an XOR/obfuscation feature as a security control.

This review did not execute the builder, compiler, generated launcher or any
shell script. It did not download dependencies or create artifacts.
