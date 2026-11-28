import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/"scripts/validate-bdfs-native-runner-profile.py"
FIXTURE=ROOT/"examples/bdfs-native-runner-profile.example.json"

def validator():
    spec=importlib.util.spec_from_file_location("bdfs_native_runner_validator",SCRIPT)
    module=importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module

def profile():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))

def test_fixture_is_valid():
    assert validator().validate(profile()) == []

def test_architecture_mismatch_is_rejected():
    data=profile(); data["image"]["architecture"]="aarch64"
    assert any("architecture must match" in e for e in validator().validate(data))

def test_mutable_digest_is_rejected():
    data=profile(); data["image"]["digest"]="latest"
    assert any("immutable sha256" in e for e in validator().validate(data))

def test_rootfs_is_not_a_bootable_vm_disk():
    data=profile(); data["image"]["artifact_kind"]="container-rootfs"
    assert any("bootable-vm-disk" in e for e in validator().validate(data))

def test_provider_denial_never_falls_back():
    data=profile(); data["fallback"]["on_provider_denial"]="incus-vm-if-policy-allows"
    assert any("provider denial must stop" in e for e in validator().validate(data))

def test_incus_fallback_requires_explicit_policy_allow():
    data=profile(); data["fallback"]["require_explicit_policy_allow"]=False
    assert any("requires explicit policy allow" in e for e in validator().validate(data))

def test_virtualization_capability_is_mandatory():
    data=profile(); data["fallback"]["require_nested_virtualization_capability"]=False
    assert any("virtualization capability" in e for e in validator().validate(data))

def test_untrusted_workload_cannot_share_privileged_runner():
    data=profile(); data["security"]["untrusted_pull_requests_share_privileged_runner"]=True
    assert any("untrusted pull requests" in e for e in validator().validate(data))

def test_cleanup_and_readback_are_mandatory():
    data=profile(); data["lifecycle"]["cleanup_required"]=False
    assert any("cleanup and independent read-back" in e for e in validator().validate(data))

def test_required_contract_fields_are_mandatory():
    data=profile(); del data["image"]
    assert any("missing top-level fields" in e for e in validator().validate(data))

def test_storage_contract_selects_readonly_dwarfs_and_writable_btrfs():
    data=profile()
    assert data["storage"]["immutable_root"] == {"backend":"dwarfs","access":"read-only"}
    assert data["storage"]["writable_layer"]["backend"] == "btrfs-subvolume"
    assert validator().validate(data) == []

def test_dwarfs_root_cannot_be_declared_writable():
    data=profile(); data["storage"]["immutable_root"]["access"]="read-write"
    assert any("DwarFS immutable root must remain read-only" in e for e in validator().validate(data))

def test_storage_namespace_requires_supported_blend_backend():
    data=profile(); data["storage"]["namespace_backend"]="magic-mount"
    assert any("supported BDFS blend backend" in e for e in validator().validate(data))

def test_storage_snapshot_policy_must_be_explicit():
    data=profile(); data["storage"]["writable_layer"]["snapshot_policy"]="automatic-unbounded"
    assert any("explicit snapshot policy" in e for e in validator().validate(data))

def test_storage_layers_must_be_secret_free():
    data=profile(); data["storage"]["secret_free"]=False
    assert any("secret-free" in e for e in validator().validate(data))

def test_kernel_policy_uses_bdfs_owned_tri_kernel_order():
    data=profile()
    assert data["kernel_policy"]["selection_order"] == [
        "https://github.com/Interested-Deving-1896/liqxanmod",
        "https://github.com/Interested-Deving-1896/liquorix-unified-kernel",
        "https://github.com/Interested-Deving-1896/xanmod-unified-kernel",
    ]
    assert validator().validate(data) == []

def test_kernel_fallback_is_only_for_confirmed_boot_failure():
    data=profile(); data["kernel_policy"]["fallback_trigger"]="build-failed"
    assert any("bootloader-confirmed failed-boot" in e for e in validator().validate(data))

def test_kernel_build_failure_does_not_switch_fallback():
    data=profile(); data["kernel_policy"]["fallback_on_build_failure"]=True
    assert any("build failure must not trigger" in e for e in validator().validate(data))

def test_unverified_kernel_manifest_cannot_execute():
    data=profile(); data["mode"]="controlled-execution"
    assert any("controlled execution requires a verified" in e for e in validator().validate(data))

def test_verified_kernel_manifest_requires_immutable_identity():
    data=profile(); data["kernel_policy"]["activation_state"]="verified"
    errors=validator().validate(data)
    assert any("immutable BDFS manifest revision" in e for e in errors)
    assert any("manifest sha256 digest" in e for e in errors)

\ndef test_linuxboot_is_preferred_only_when_platform_is_qualified():
    data=profile()
    assert data["boot_policy"]["strategy"] == "linuxboot-preferred-when-qualified"
    assert data["boot_policy"]["require_platform_evidence"] is True
    assert validator().validate(data) == []

def test_linuxboot_firmware_artifact_requires_immutable_identity():
    data=profile(); data["boot_policy"]["firmware_artifact"]["digest"]="latest"
    assert any("LinuxBoot firmware artifact must have an immutable sha256 digest" in e for e in validator().validate(data))

def test_linuxboot_fallback_requires_qualified_compatibility_and_policy():
    data=profile(); data["boot_policy"]["fallback"]["require_explicit_policy_allow"]=False
    assert any("native boot fallback requires qualified compatibility evidence" in e for e in validator().validate(data))

def test_linuxboot_cannot_bypass_provider_denial():
    data=profile(); data["boot_policy"]["fallback"]["on_provider_denial"]="native-uefi-os-bootloader"
    assert any("provider denial must stop" in e for e in validator().validate(data))

def test_linuxboot_platform_firmware_is_never_mutated_by_runner_contract():
    data=profile(); data["boot_policy"]["firmware_mutation"]=True
    assert any("must not flash or mutate platform firmware" in e for e in validator().validate(data))

def test_unverified_linuxboot_manifest_cannot_execute():
    data=profile(); data["mode"]="controlled-execution"
    assert any("controlled execution requires a verified BDFS LinuxBoot manifest" in e for e in validator().validate(data))

def test_verified_linuxboot_manifest_requires_immutable_identity():
    data=profile(); data["boot_policy"]["activation_state"]="verified"
    errors=validator().validate(data)
    assert any("immutable BDFS manifest revision" in e for e in errors)
    assert any("manifest sha256 digest" in e for e in errors)
