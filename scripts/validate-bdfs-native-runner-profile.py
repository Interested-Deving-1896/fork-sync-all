#!/usr/bin/env python3
"""Offline structural and safety validation for BDFS-native runner profiles."""
import argparse
import json
import re
import sys
from pathlib import Path

ARCHITECTURES = {"x86_64", "aarch64", "armv7", "riscv64", "other"}
PROVIDERS = {"github", "gitlab", "gitea", "forgejo", "codeberg", "generic"}

def validate(data):
    errors = []
    if not isinstance(data, dict):
        return ["profile must be a JSON object"]
    required = {"schema_version","profile_id","mode","workload","image","provider_preference","fallback","security","lifecycle","kernel_policy","boot_policy"}
    missing = sorted(required - data.keys())
    if missing:
        return ["missing top-level fields: " + ", ".join(missing)]
    if data["schema_version"] != 1: errors.append("schema_version must be 1")
    if data["mode"] not in {"audit-only","plan-only","controlled-execution"}: errors.append("mode is invalid")
    workload,image,provider,fallback,security,lifecycle = (data[k] for k in ("workload","image","provider_preference","fallback","security","lifecycle"))
    kernel_policy=data.get("kernel_policy")\n    boot_policy=data.get("boot_policy")
    for name,obj in (("workload",workload),("image",image),("provider_preference",provider),("fallback",fallback),("security",security),("lifecycle",lifecycle),("kernel_policy",kernel_policy),("boot_policy",boot_policy)):
        if not isinstance(obj,dict): errors.append(name + " must be an object")
    if errors: return errors
    if workload.get("architecture") not in ARCHITECTURES or image.get("architecture") not in ARCHITECTURES: errors.append("architecture must be recognized")
    if workload.get("architecture") != image.get("architecture"): errors.append("workload architecture must match image architecture")
    storage=data.get("storage",{})
    if not isinstance(storage,dict):
        errors.append("storage must be an object")
    else:
        if storage.get("namespace") != "bdfs-blended-unified":
            errors.append("storage namespace must be bdfs-blended-unified")
        if storage.get("namespace_backend") not in {"kernel-bdfs-blend","userspace-overlayfs"}:
            errors.append("storage namespace backend must be a supported BDFS blend backend")
        immutable=storage.get("immutable_root",{})
        if not isinstance(immutable,dict) or immutable.get("backend") != "dwarfs" or immutable.get("access") != "read-only":
            errors.append("DwarFS immutable root must remain read-only")
        writable=storage.get("writable_layer",{})
        if not isinstance(writable,dict) or writable.get("backend") not in {"btrfs-subvolume","tmpfs"}:
            errors.append("writable layer must explicitly select Btrfs subvolume or tmpfs")
        elif writable.get("ephemeral") is not True or writable.get("snapshot_policy") not in {"controlled","disabled"}:
            errors.append("writable layer must be ephemeral with an explicit snapshot policy")
        if storage.get("copy_up") is not True:
            errors.append("blend namespace must require copy-up for writes to immutable lower content")
        if storage.get("archive_store") not in {"btrfs-backed-image-store","dwarfs-backed-archive","none"}:
            errors.append("archive_store must explicitly identify the BDFS image/archive storage tier")
        if storage.get("secret_free") is not True:
            errors.append("all BDFS image, layer, cache and snapshot inputs must remain secret-free")
    expected_kernel_order = [
        "https://github.com/Interested-Deving-1896/liqxanmod",
        "https://github.com/Interested-Deving-1896/liquorix-unified-kernel",
        "https://github.com/Interested-Deving-1896/xanmod-unified-kernel",
    ]
    if kernel_policy.get("authority") != "bdfs-tri-kernel-manifest" or kernel_policy.get("profile_id") != "bdfs-linux-tri-kernel":
        errors.append("kernel policy must reference the BDFS-owned tri-kernel manifest")
    if kernel_policy.get("selection_order") != expected_kernel_order:
        errors.append("kernel order must be Liqxanmod, Liquorix Unified Kernel, then XanMod Unified Kernel")
    if kernel_policy.get("activation_state") not in {"draft","verified","blocked"}:
        errors.append("kernel activation_state must be draft, verified or blocked")
    if kernel_policy.get("fallback_trigger") != "bootloader-confirmed-failed-boot":
        errors.append("kernel fallback requires bootloader-confirmed failed-boot evidence")
    if kernel_policy.get("fallback_on_build_failure") is not False:
        errors.append("kernel build failure must not trigger boot fallback")
    if kernel_policy.get("preserve_recovery_entry") is not True:
        errors.append("kernel policy must preserve the existing recovery entry")
    if kernel_policy.get("require_verified_artifacts") is not True or kernel_policy.get("require_module_compatibility") is not True:
        errors.append("kernel artifacts and BDFS module compatibility must be independently verified")
    if kernel_policy.get("activation_state") == "verified":
        if not re.fullmatch(r"[a-f0-9]{40,64}",str(kernel_policy.get("manifest_revision",""))):
            errors.append("verified kernel policy requires an immutable BDFS manifest revision")
        if not re.fullmatch(r"sha256:[a-f0-9]{64}",str(kernel_policy.get("manifest_digest",""))):
            errors.append("verified kernel policy requires a manifest sha256 digest")
    if data.get("mode") == "controlled-execution" and kernel_policy.get("activation_state") != "verified":
        errors.append("controlled execution requires a verified BDFS tri-kernel manifest")
    if boot_policy.get("authority") != "bdfs-boot-manifest" or boot_policy.get("profile_id") != "bdfs-linuxboot-first":
        errors.append("boot policy must reference the BDFS-owned LinuxBoot manifest")
    if boot_policy.get("strategy") != "linuxboot-preferred-when-qualified":
        errors.append("LinuxBoot must be preferred when the exact platform is qualified")
    if boot_policy.get("activation_state") not in {"draft","verified","blocked"}:
        errors.append("boot activation_state must be draft, verified or blocked")
    firmware=boot_policy.get("firmware_artifact",{})
    if not isinstance(firmware,dict):
        errors.append("LinuxBoot firmware_artifact must be an object")
    else:
        if firmware.get("target") not in {"uefi-dxe","coreboot-payload"}:
            errors.append("LinuxBoot firmware target must be an explicit supported integration point")
        if not re.fullmatch(r"sha256:[a-f0-9]{64}",str(firmware.get("digest",""))):
            errors.append("LinuxBoot firmware artifact must have an immutable sha256 digest")
        if not re.fullmatch(r"[a-f0-9]{40,64}",str(firmware.get("source_revision",""))):
            errors.append("LinuxBoot firmware artifact must pin an immutable source revision")
        if not firmware.get("artifact_id"):
            errors.append("LinuxBoot firmware artifact_id is required")
    if boot_policy.get("runtime_userspace") != "u-root":
        errors.append("runner LinuxBoot runtime must explicitly select the u-root userspace")
    if boot_policy.get("handoff") != "verified-kexec":
        errors.append("LinuxBoot must verify the selected OS kernel before kexec handoff")
    if boot_policy.get("require_platform_evidence") is not True:
        errors.append("LinuxBoot requires exact platform and firmware compatibility evidence")
    boot_fallback=boot_policy.get("fallback",{})
    if not isinstance(boot_fallback,dict) or boot_fallback.get("strategy") != "platform-native-os-bootloader":
        errors.append("LinuxBoot fallback must be the qualified native UEFI OS boot path")
    elif boot_fallback.get("when_linuxboot_unsupported") != "qualified-platform-compatibility-only" or boot_fallback.get("require_explicit_policy_allow") is not True:
        errors.append("native boot fallback requires qualified compatibility evidence and explicit policy allow")
    if not isinstance(boot_fallback,dict) or boot_fallback.get("on_provider_denial") != "stop":
        errors.append("provider denial must stop and must never be bypassed by a boot fallback")
    if boot_policy.get("preserve_recovery_entry") is not True:
        errors.append("LinuxBoot policy must preserve a known-good recovery entry")
    if boot_policy.get("firmware_mutation") is not False:
        errors.append("runner contract must not flash or mutate platform firmware")
    if boot_policy.get("activation_state") == "verified":
        if not re.fullmatch(r"[a-f0-9]{40,64}",str(boot_policy.get("manifest_revision",""))):
            errors.append("verified LinuxBoot policy requires an immutable BDFS manifest revision")
        if not re.fullmatch(r"sha256:[a-f0-9]{64}",str(boot_policy.get("manifest_digest",""))):
            errors.append("verified LinuxBoot policy requires a manifest sha256 digest")
    if data.get("mode") == "controlled-execution" and boot_policy.get("activation_state") != "verified":
        errors.append("controlled execution requires a verified BDFS LinuxBoot manifest")
    if image.get("artifact_kind") != "bootable-vm-disk": errors.append("artifact_kind must be bootable-vm-disk; rootfs/archive is not a VM disk")
    if image.get("format") not in {"qcow2","raw","ova","vmdk"}: errors.append("image format is unsupported")
    if not re.fullmatch(r"sha256:[a-f0-9]{64}",str(image.get("digest",""))): errors.append("image digest must be immutable sha256:<64 lowercase hex>")
    source=image.get("source",{})
    if not isinstance(source,dict) or not re.fullmatch(r"[a-f0-9]{40,64}",str(source.get("revision",""))): errors.append("image source must pin an immutable commit")
    if provider.get("strategy") != "ask-first" or not provider.get("eligible_providers") or not set(provider.get("eligible_providers",[])) <= PROVIDERS: errors.append("provider preference must be ask-first with known providers")
    if fallback.get("strategy") != "ask-second": errors.append("fallback strategy must be ask-second")
    if fallback.get("on_provider_denial") != "stop": errors.append("provider denial must stop; Incus must not bypass permission")
    if fallback.get("on_provider_unsupported") not in {"stop","incus-vm-if-policy-allows"}: errors.append("unsupported-provider fallback disposition is invalid")
    if fallback.get("on_provider_unsupported") == "incus-vm-if-policy-allows" and fallback.get("require_explicit_policy_allow") is not True: errors.append("Incus fallback requires explicit policy allow")
    if fallback.get("require_nested_virtualization_capability") is not True: errors.append("Incus VM fallback requires verified virtualization capability")
    if security.get("credentials") != "short-lived-scoped-at-authorized-boundary": errors.append("credentials must be short-lived and injected at authorized boundary")
    if security.get("host_mounts") != "none-by-default" or security.get("signing_keys_in_image") is not False: errors.append("host mounts must be absent by default and signing keys must not be baked into images")
    if security.get("untrusted_pull_requests_share_privileged_runner") is not False: errors.append("untrusted pull requests cannot share privileged runners")
    if any(lifecycle.get(k) is not True for k in ("ephemeral","lease_required","cleanup_required","independent_readback_required")): errors.append("ephemeral lease, cleanup and independent read-back are mandatory")
    return errors

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile",type=Path)
    args=parser.parse_args()
    try: data=json.loads(args.profile.read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc),file=sys.stderr); return 2
    errors=validate(data)
    if errors:
        for error in errors: print("ERROR: " + error,file=sys.stderr)
        return 1
    print("OK: " + str(args.profile) + " satisfies BDFS-native runner safety invariants")
    return 0

if __name__ == "__main__": raise SystemExit(main())
