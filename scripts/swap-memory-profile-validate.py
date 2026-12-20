#!/usr/bin/env python3
"""Offline fail-closed validator/planner for UAAPI swap-memory profiles.

Consumes supplied JSON only. No probes, network, allocation, activation,
formatting, mounting, conversion, data movement or authorization occurs.
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from typing import Any

KINDS = {"swap_file", "swap_partition", "romfs", "tarball"}
ROLES = {"swap_file": "active_swap_backing", "swap_partition": "active_swap_backing",
         "romfs": "read_only_image_source", "tarball": "read_only_image_source"}

class ProfileError(ValueError): pass

def validate(profile: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(profile, dict):
        raise ProfileError("profile must be an object")
    kind = profile.get("subengine_kind")
    if profile.get("schema_version") != "1.0" or profile.get("engine_kind") != "agnostic_swap_memory":
        raise ProfileError("unsupported schema or engine kind")
    if kind not in KINDS or profile.get("role") != ROLES.get(kind):
        raise ProfileError("subengine and role are incompatible")
    if profile.get("safety") != {"authorization_granted": False, "mutation_enabled": False, "implicit_conversion": False}:
        raise ProfileError("profile cannot grant authority, mutation or implicit conversion")
    if profile.get("freshness", {}).get("state") != "fresh":
        raise ProfileError("profile evidence is not fresh")
    if profile.get("availability") != "available":
        raise ProfileError("profile is not available")
    backing = profile.get("backing")
    if not isinstance(backing, dict):
        raise ProfileError("backing object is required")
    expected = {"swap_file":"file", "swap_partition":"partition", "romfs":"romfs", "tarball":"tarball"}[kind]
    if set(backing) != {expected}:
        raise ProfileError("backing kind does not match the subengine")
    activation = profile.get("activation", {}).get("state")
    if kind in {"romfs", "tarball"} and activation != "not_applicable":
        raise ProfileError("read-only image sources cannot be active swap")
    if kind == "swap_file":
        file = backing[expected]
        if file.get("filesystem_support") != "supported":
            raise ProfileError("swap-file filesystem support is not confirmed")
        if file.get("allocation_state") == "unknown":
            raise ProfileError("swap-file allocation state is unknown")
    if kind == "swap_partition":
        part = backing[expected]
        if part.get("partition_type") != "linux_swap" or part.get("format_state") != "swap_signature_present":
            raise ProfileError("swap partition type or signature is not confirmed")
    if kind == "romfs":
        image = backing[expected]
        if image.get("read_only") is not True or image.get("mountable") is not False:
            raise ProfileError("RomFS must remain a read-only non-swap image source")
    if kind == "tarball":
        archive = backing[expected]
        if archive.get("read_only") is not True or archive.get("validated") is not True:
            raise ProfileError("TarBall must be a validated read-only archive source")
    return {"profile_id":profile.get("profile_id"), "subengine_kind":kind,
            "role":ROLES[kind], "status":"valid", "activation_observed":activation,
            "active_swap_backing_profile":kind in {"swap_file","swap_partition"},
            "requires_fresh_live_evidence_and_authorized_operation":True,
            "execution":{"network_accessed":False,"mutation_enabled":False,"storage_allocated":False,
                         "activation_performed":False,"image_converted":False,"data_moved":False,
                         "authorization_granted":False}}

def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    args=parser.parse_args()
    try:
        item=json.loads(args.input.read_text(encoding="utf-8"))
        result=validate(item)
    except (OSError,json.JSONDecodeError,ProfileError) as exc:
        print(json.dumps({"status":"invalid","error":str(exc)}),file=sys.stderr)
        return 2
    print(json.dumps(result,sort_keys=True,indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
