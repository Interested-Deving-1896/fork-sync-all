# FSA integration plan: Anacron supply-chain finding and Linux kernel optimization

**Date:** 2026-12-25  
**Status:** evidence contract and integration plan; no production actions.

# Linux supply-chain finding and kernel optimization assessment

**Assessment date:** 2026-12-25  
**Mode:** evidence-led, read-only integration planning; no live host remediation, kernel installation, package deployment, or release.

## Finding A — Debian Anacron backdoor

Track **CVE-2026-159651**. The affected upstream Debian package versions are anacron **2.3-46 through 2.3-53**; Ubuntu 26.10 package **2.3-50ubuntu1** is explicitly identified as affected. Debian's fixed version is **2.3-53.1**. Debian 12 (bookworm) and Debian 13 (trixie) are listed as not affected because their package versions predate the malicious change. Do not infer derivative status from a distro family name: inspect the actual package source/version and vendor advisory.

The payload is unknown. A package update removes the known backdoor code but does not establish whether a host was previously compromised. If an affected package was installed, preserve evidence and follow the distribution's incident-response guidance; do not claim compromise or clean status from package version alone.

**Defensive inventory check (read-only):**
```sh
apt-cache policy anacron
dpkg-query -W -f='${Package} ${Version}\n' anacron 2>/dev/null || true
```
Compare the installed version against the affected range and the distribution's own fixed-version advisory. Never run a payload, create a trigger file, or test the backdoor on a production host.

## Finding B — x86 memory-management optimization

Track upstream commit **`909bdfd52e61aecc9cbceee0b95087524003e368`**, subject **`x86/mm: Remove the zapped-entry checks`**, authored by Kiryl Shutsemau. It removes 67 lines across five kernel files. The commit was merged into the **tip x86/mm development branch**; confirm its ancestry in the exact kernel source revision before treating it as present in a release or vendor branch.

The reported gains were measured in a KVM guest on Zen 4 with SafeRET enabled: 6% for 1 GiB anonymous-memory `MADV_DONTNEED`, 8% for shared-memory `MADV_DONTNEED`, and 5% for `munmap()`; transparent huge pages were unchanged. These are workload-specific results, not general CPU-performance guarantees. The change does not disable SafeRET/SRSO mitigation. Do not disable mitigations to chase performance.

## Shared acceptance requirements

- Record source URL, provider, package/kernel identity, full commit SHA, observation time, and evidence completeness.
- Separate confirmed upstream facts from derivative-package status and local-system observations.
- Treat missing, stale, conflicting, or incomplete evidence as **unknown**, never as safe/passed.
- Keep security disposition separate from performance qualification.
- Require exact source ancestry, supported configuration, build success, regression tests, and reproducible benchmark metadata before promotion.
- No automatic package installation, kernel installation, bootloader changes, reboot, mitigation changes, release, or mirror propagation.
- Preserve human approval and rollback/recovery gates for any future mutation.

## Primary references

- Debian CVE tracker: https://security-tracker.debian.org/tracker/CVE-2026-159651
- CVE record: https://www.cve.org/CVERecord?id=CVE-2026-159651
- Google Security disclosure (oss-security): https://www.openwall.com/lists/oss-security/2026/12/24/12
- Debian fixed commit: https://salsa.debian.org/debian/anacron/-/commit/1a02eb9a1b1adfa23c789dfcfadab5324d498ad7
- Kernel tip commit: https://git.kernel.org/tip/909bdfd52e61aecc9cbceee0b95087524003e368
- Kernel patch discussion: https://lists.openwall.net/linux-kernel/2026/11/05/2059
- Performance report: https://www.phoronix.com/news/Linux-7.5-x86-mm


## FSA responsibilities

FSA is the cross-repository control plane, not the authority that decides a host is uncompromised or a kernel is safe. It should:

1. Register CVE-2026-159651 and the kernel commit as separate evidence records.
2. Track upstream commit ancestry and each downstream repository's exact base revision independently.
3. Collect package manifests/SBOMs and kernel build provenance from BDFS, LKFM, and kernel providers.
4. Reconcile conflicting or stale evidence and expose explicit `unknown`, `affected`, `fixed`, and `not_affected` states with source provenance.
5. Gate downstream PRs and build promotion on domain-owner attestations; never infer security approval from a successful build.
6. Reuse existing evidence, commit-lifecycle, branch/head, merge-readiness and authorization gates. Do not create duplicate registries or collectors.

The existing FSA authorization boundary remains in force: repository branches, commits, documentation, tests and draft PRs are permitted; merging, production activation, provider writes, credential changes, releases, deployments and mirror propagation remain excluded absent separate explicit authorization.

## Integration sequence

- LKFM owns kernel patch applicability, security posture and kernel promotion policy.
- BDFS consumes signed/provenanced kernel and package evidence and applies image/package gates.
- UAAPI exposes provider-neutral evidence adapters.
- The AI framework may summarize and recommend, but may not self-approve or execute remediation.
- Made-To-Last-Infrastructure consumes status for infrastructure-level compliance reporting.
- Liqxanmod, Liquorix and XanMod validate their own exact source trees and build outputs.

## Required FSA evidence record

Each observation must include `finding_id`, `source_uri`, `provider`, `repository`, `package_or_kernel`, `version_or_full_sha`, `scope`, `observed_at`, `evidence_completeness`, `disposition`, `limitations`, and `approval_required`. Unknown or conflicting observations fail closed.
