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


## Pinned SHC source review (2026-12-06)

A focused read-only source review was completed against
`Convert-ShellScript-to-Binary@b6fee56b8f7b4bb9d6022f1effb75a700cf60c30`.
Files inspected included `README.md`, `shc-3.8.9.c`, `shc.c`,
`makefile`, `shc.1` and `LICENSE`. The repository declares GPL-2.0;
this is not a legal compatibility determination or a full audit.

Observed behavior and blockers for direct adoption:

- SHC is a wrapper generator, not a native shell-to-machine-code compiler.
  Its own documentation says the output still depends on the selected shell
  interpreter and invokes that interpreter with `-c`; it does not make the
  script self-contained or faster.
- The implementation encodes/encrypts the script using an embedded
  Alleged-RC4-style routine. This is reversible obfuscation, not a
  confidentiality guarantee or secure secret-storage mechanism.
- When built without the traceable option, generated binaries include an
  `untraceable()` path that attempts to inspect/attach to the parent process
  and can kill the process when tracing is detected. This anti-debugging /
  anti-analysis behavior is incompatible with ASBE's transparent,
  auditable packaging requirements and is excluded.
- The Makefile exposes environment-controlled compiler selection and flags
  (`CC` / `CFLAGS`) and includes a test target that compiles and executes a
  generated test wrapper. The upstream `install` target writes into a global
  installation prefix. None of these actions are appropriate as an implicit
  engine operation.
- The generated wrapper has platform/runtime assumptions and an argument-size
  limitation documented by the project. It requires explicit interpreter and
  target compatibility reporting.
- GPL-2.0 obligations require a separate compatibility and distribution review
  before copying, modifying, linking or redistributing SHC code.

Decision: **do not vendor or invoke SHC as-is**. Retain it as a packaging
reference only. The anti-tracing/anti-analysis behavior, encryption/obfuscation
feature and global install path are not to be enabled or reproduced in ASBE.
Any future adapter should be independently implemented around transparent
script invocation, with pinned compiler identity and flags, a disposable
no-network build sandbox, resource limits, no anti-debugging or stealth
behavior, explicit interpreter/runtime dependencies, artifact digest,
provenance and SBOM.

This review did not compile SHC, run its Makefile, execute a generated binary
or shell script, install files, or download dependencies.


## Pinned binsh source review (2026-12-06)

A focused read-only review was completed against
`binsh@9d791f3d07b89318aba8359bd361bd26280912c1`, including
`README.md`, `binsh.c`, `encrypt.c`, `build.sh` and `LICENSE`.
The project declares GPL-3.0. This is not a full security or legal audit.

Observed behavior and limitations:

- The wrapper embeds an encrypted script constant, decrypts it at runtime,
  writes it through a pipe to the selected interpreter and invokes that
  interpreter with `execve`. It is therefore not a self-contained native
  executable; the interpreter remains a runtime dependency.
- The README describes a simple key-based symmetric transformation intended
  to frustrate inspection. This is obfuscation, not a defensible confidentiality
  mechanism. Passphrases or keys must not be treated as secret storage.
- The build script uses unquoted positional parameters and command
  substitution while generating a C preprocessor definition. Input paths and
  passphrases containing shell metacharacters, whitespace or crafted output
  can be mishandled; this is not an acceptable hardened source-generation
  interface.
- The build script compiles helper programs and writes output in its current
  working directory. It does not provide a disposable isolated workspace,
  pinned compiler identity, network isolation, resource limits, reproducible
  build metadata, artifact provenance or an SBOM.
- The runtime wrapper writes decrypted script bytes to a pipe one byte at a
  time and does not check each write result. Error handling and large-input
  behaviour need independent redesign before any production implementation.
- GPL-3.0 requires a separate compatibility and distribution review before
  copying, modifying, linking or redistributing code.

Decision: **do not vendor or invoke binsh as-is**. Retain it as a design
reference for interpreter/argument/environment forwarding only. Do not
reproduce its encryption/obfuscation as a security feature. A future ASBE
adapter should be independently implemented, transparent, hardened and
isolated, with explicit runtime dependency disclosure, pinned toolchain,
artifact digest, provenance and SBOM.

This review did not compile the project, run `build.sh`, execute a generated
binary or script, install files, or download dependencies.


## Independent adapter readiness gate

The current FSA declaration is inert. A future adapter must be a separate
implementation and review phase; the presence of a contract or compiler must
never implicitly enable execution. Before considering enablement, require:

1. **Input boundary:** immutable source snapshot and digest; explicit input and
   output roots; regular-file checks; symlink containment; traversal and
   collision rejection; strict output-name validation.
2. **Pinned toolchain:** allowlisted compiler/linker/SDK identities, exact
   versions, dependency lock/manifests, source revisions and effective flags.
   Do not accept caller-supplied shell command strings or arbitrary compiler
   flags.
3. **Enforced isolation:** disposable workspace, non-privileged identity,
   filesystem boundary, resource/time/output quotas and network disabled by
   default. Verify the actual backend's enforcement; a YAML boolean or
   container label alone is not evidence of isolation.
4. **Transparent packaging only:** conventional shell wrapper/package;
   explicit interpreter/runtime dependencies; no shellcode, payload
   conversion, stealth, evasion, persistence, anti-debugging, anti-analysis,
   in-memory loader, polymorphic mutation or obfuscation.
5. **Evidence bundle:** artifact SHA-256, normalized inputs, toolchain
   identity, reproducibility result, provenance and SBOM. Fail closed when
   required evidence is missing or inconsistent.
6. **No implicit side effects:** never execute source scripts or built
   artifacts as part of build; no automatic install, upload, publication or
   deployment. Each later writer remains separately gated.
7. **Authorization and ownership:** route every future state-changing writer
   through the existing FSA Global Authorization Gate (#1011) and the
   established owning writer. Do not create a second policy authority or
   bypass the writer-boundary controls.
8. **Verification:** adversarial tests for path/symlink attacks, hostile
   output names, toolchain substitution, resource exhaustion, network
   attempts, malformed provenance/SBOM and authorization bypass.

Future results should preserve distinct classifications for validation
failure, unsupported target, policy denial, unavailable toolchain, isolation
failure, build failure and evidence-generation failure. Do not report a build
as successful if evidence generation or policy checks fail.

This is a readiness specification only. It does not add a route, workflow,
builder, artifact writer or enablement switch. FSA remains disabled-by-default
and contract-only until implementation, isolation evidence, conformance tests
and separate authorization are all reviewed.


## Build-result and evidence contract (v1.0)

FSA vendors the UAAPI companion result schema at
`fsa-api/schema/agnostic-shell-binary-result.schema.json`. The declaration
references it as a contract only; no builder, route, artifact writer or
activation control is introduced.

The result distinguishes validation failure, unsupported target, policy
denial, unavailable toolchain, isolation failure, build failure and
evidence-generation failure. A future successful result must bind request and
source digests to the target, pinned compiler/container identity, artifact
digest, runtime dependencies, provenance digest, SBOM digest and reproducibility
outcome. Failed results cannot claim an artifact.

Artifact execution remains not performed and network access remains disabled.
A successful build result would not authorize execution, installation,
publication, upload or deployment. Any future state-changing writer remains
subject to the existing Global Authorization Gate (#1011) and its owning
writer; this result schema grants no permission.


### Result evidence validation hardening

The offline result validator now rejects unsafe absolute or traversal artifact paths, requires a supported pinned-toolchain evidence shape for successful results, validates runtime dependency declarations and evidence digests, and requires the evidence artifact digest to match the declared artifact digest. Failed results cannot claim an artifact. These checks inspect only the supplied result object; they do not open artifact paths, read artifact bytes, execute outputs, or authorize builds. The JSON Schema also constrains artifact paths to relative POSIX-style paths without traversal segments.
