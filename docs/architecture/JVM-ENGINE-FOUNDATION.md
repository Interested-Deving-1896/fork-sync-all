JVM Engine foundation — architecture and ownership

Status: proposal / architecture foundation only. This document does not admit upstream source, build or publish artifacts, or claim JVM compatibility.

Purpose and ownership

FSA owns source admission, immutable revision pinning, authorization, build orchestration, provenance/evidence and release lifecycle. BDFS owns host/target capability discovery, runtime and userspace qualification, isolation and blended-namespace integration. KPort owns runtime-provider selection, capability contracts, dependency/package policy, target-native packaging and delivery. These responsibilities must compose; do not duplicate package managers, environment managers, namespace managers or release orchestrators.

The 17 supplied repositories are a portfolio, not one JVM implementation:

- jvm.go: Go-based toy JVM implementation; experimental VM candidate.
- jvm: Rust JVM implementation; experimental candidate. Its VM crate README describes a Java SE 8-based implementation; this is a project claim, not verified compatibility. The checked revision is `3c97b00d0c1afa8f544b4364161b75bbddbfaeeb` (tree `b4f2ffa19944c538a8c53c52a01a154c8e01dc93`). Cargo workspace includes class-file parsing, VM, tooling and a test harness; Cargo.toml selects LLVM 22 through inkwell, so build prerequisites and platform support must be verified before CI adoption.
- miniJVM: C-based minimal/cross-platform JVM candidate. Checked-in LICENSE text identifies `/minijvm/java/` as GPL-2.0 and other portions as MIT; file-by-file boundaries and third-party bundled code still require audit before selecting what can be reused. Do not classify the entire repository under one permissive license.
- portable-files: Scala filesystem library for JVM and Scala.js; library, not a VM.
- awesome-jvm: curated catalogue (CC0); discovery metadata only, not an executable dependency.
- jdwpfs: Go/FUSE/JDWP debugging filesystem (LGPL-3.0); optional host-specific diagnostic tool.
- jvm-tools: Java troubleshooting, monitoring and profiling tools (Apache-2.0); optional operations tooling.
- reactive-streams-jvm: JVM reactive-streams specification/API (MIT-0); API contract, not a runtime.
- jvm-sandbox: JVM AOP/instrumentation framework (LGPL-3.0); optional instrumentation, not OS isolation.
- zen: Rust rules engine with Java/Kotlin and other language bindings; optional policy integration, not a JVM.
- jvms: Windows JDK version manager; Windows-specific developer tooling, not a portable runtime.
- junit-framework: Java/JVM test framework (EPL-2.0); test tooling, not a runtime.
- okhttp: Kotlin HTTP client for JVM/Android/GraalVM (Apache-2.0); library.
- Nucleus: Gradle plugin for packaging JVM desktop applications (MIT); packaging frontend, not a runtime.
- reactor-core: Java reactive foundation for JVM (Apache-2.0); library.
- jvm-profiler: Java profiling agent. Its LICENSE contains Apache-2.0 text plus an embedded Etsy MIT notice; the repository also contains `epl-v10.txt` and NOTICE. Treat licensing as multi-component and complete dependency/file attribution review before redistribution; metadata alone is insufficient.
- rules_jvm_external: Bazel rules for Maven artifacts (Apache-2.0); build/dependency tooling, not a runtime.

The supplied set does not establish that a mainstream OpenJDK/HotSpot distribution is included. The Rust `jvm` project states that its VM is based on Java SE 8, but that claim is not a compatibility certification; the Go `jvm.go` README explicitly describes it as a toy JVM far from complete. Treat both as experimental research candidates until conformance tests establish otherwise. Do not silently assume one. Build frontends (Gradle, Maven, Bazel, Cargo, Go, C toolchains) and compilers are separate from runtime providers.

Required contracts and gates

1. Source manifest: canonical repository, immutable commit, license evidence, provenance, digest, dependency lock data, security review and admission decision.
2. Build evidence: frontend/compiler/toolchain versions, host image, flags, locked dependencies, SBOM, tests, artifact digest and reproducibility result.
3. Runtime provider: distinct provider identity, version, supported class-file and Java API profile, native-interface support, GC/threading/JIT/AOT limitations and security model.
4. Target qualification: OS/distribution/release, architecture, ABI/libc, kernel, filesystem, CPU features, memory limits, certificates/trust store, networking, isolation and lifecycle tests.
5. Package acceptance: provider + target + package format + dependency policy + provenance + BDFS qualification evidence + FSA admission/build evidence.
6. Promotion: explicit authorization after all applicable gates. No release or deployment is implied by repository presence or this proposal.

Use statuses: supported, partial, adapter-required, unsupported, blocked. A successful compile or a runtime that starts does not establish compatibility. Qualify each implementation and each OS/architecture combination separately. Do not treat experimental VMs as interchangeable fallbacks.

Security and licensing

JDWP, JMX, attach APIs and profiling agents are privileged interfaces; remote exposure must be disabled by default and access explicitly controlled. A JVM instrumentation or security-manager feature is not a substitute for kernel namespaces, seccomp, cgroups or MAC policy. Review LGPL/EPL obligations before redistribution. miniJVM reuse is restricted by component-specific GPL-2.0/MIT licensing pending file-level mapping; jvm-profiler requires Apache-2.0/EPL-1.0/third-party MIT attribution review before redistribution. Do not import either wholesale before that review.

MicroG boundary

A JVM Engine may provide an intermediate host for extracted platform-neutral MicroG logic only after GmsCore has a verified source-level module boundary, neutral API contracts and tests. It does not make Android framework APIs, Binder, PackageManager, Android manifests, APKs or Android services portable. Android remains a first-class adapter; container/VM/Android-compatible runtime remains an optional compatibility path. No MicroG support is claimed here.

Candidate review update: Rust `jvm` is the first candidate for a controlled build-and-test evaluation, pinned to commit `3c97b00d0c1afa8f544b4364161b75bbddbfaeeb`. Its declared Java SE 8 basis is not yet independently validated; no runtime build or conformance suite has been run in this work. `jvm.go` remains a toy/reference implementation, not a production fallback. `miniJVM` and `jvm-profiler` remain excluded from bulk import pending licensing and provenance review.\n\nInitial status: partial / design only. No candidate has been admitted, built, signed, packaged, deployed or runtime-qualified by this document. Do not include SafetyNet or Play Integrity bypass components.

Repository-specific ownership: FSA must implement admission/build/evidence/release workflows and consume BDFS/KPort decisions; it must not own target runtime qualification or package installation.