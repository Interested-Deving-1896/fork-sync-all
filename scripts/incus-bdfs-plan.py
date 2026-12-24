#!/usr/bin/env python3
"""Deterministic, side-effect-free planner for FSA Incus + BDFS profiles.

This first implementation intentionally supports plan-only profiles. It never
contacts Incus, BDFS, GitHub Actions, or a runner provider.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


HEX_OBJECT = re.compile(r"^[0-9a-f]{40,64}$")
SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")


class ProfileError(ValueError):
    """Raised when a profile is incomplete or unsafe to plan."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ProfileError(message)


def validate_plan_profile(profile: object) -> dict:
    require(isinstance(profile, dict), "profile must be a JSON object")
    allowed = {"schema_version", "profile_id", "mode", "description", "authorization_ref",
               "source", "incus", "bdfs", "resources", "labels"}
    required = {"schema_version", "profile_id", "mode", "source", "incus", "bdfs", "resources"}
    require(required.issubset(profile), "profile is missing required fields")
    require(set(profile).issubset(allowed), "profile contains unsupported fields")
    if "description" in profile:
        require(isinstance(profile["description"], str) and len(profile["description"]) <= 500,
                "description must be a string of at most 500 characters")
    if "authorization_ref" in profile:
        require(isinstance(profile["authorization_ref"], str) and
                1 <= len(profile["authorization_ref"]) <= 256,
                "authorization_ref must be a non-empty opaque reference")
    require(profile.get("schema_version") == "1.0", "unsupported schema_version")
    require(isinstance(profile.get("profile_id"), str), "profile_id is required")
    require(bool(re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,95}", profile["profile_id"])),
            "profile_id has an invalid format")
    # Execution remains disabled in this tranche even if an authorization_ref
    # is supplied. Real execution requires separately implemented gates.
    require(profile.get("mode") == "plan-only",
            "only mode=plan-only is supported; execution is disabled")

    source = profile.get("source")
    require(isinstance(source, dict), "source must be an object")
    require(set(source) == {"repository", "ref", "commit", "tree"},
            "source must contain only repository, ref, commit, and tree")
    require(bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",
                              str(source.get("repository", "")))),
            "source.repository must be owner/name")
    require(isinstance(source.get("ref"), str) and bool(source["ref"]),
            "source.ref is required")
    for field in ("commit", "tree"):
        require(isinstance(source.get(field), str) and
                bool(HEX_OBJECT.fullmatch(source[field])),
                f"source.{field} must be a full Git object ID")

    incus = profile.get("incus")
    require(isinstance(incus, dict), "incus must be an object")
    require({"instance_type", "image_fingerprint", "profile_refs", "required_capabilities"}.issubset(incus),
            "incus is missing required fields")
    require(set(incus).issubset({"instance_type", "image_alias", "image_fingerprint",
                                 "profile_refs", "required_capabilities"}),
            "incus contains unsupported fields")
    if "image_alias" in incus:
        require(isinstance(incus["image_alias"], str) and bool(incus["image_alias"]),
                "incus.image_alias must be a non-empty string")
    require(incus.get("instance_type") in ("container", "virtual-machine"),
            "incus.instance_type is unsupported")
    require(isinstance(incus.get("image_fingerprint"), str) and
            bool(re.fullmatch(r"[0-9a-f]{64}", incus["image_fingerprint"])),
            "incus.image_fingerprint must be a SHA-256 fingerprint")
    for field in ("profile_refs", "required_capabilities"):
        values = incus.get(field)
        require(isinstance(values, list) and all(isinstance(v, str) and v for v in values),
                f"incus.{field} must be an array of non-empty strings")
        require(len(values) == len(set(values)), f"incus.{field} must be unique")
    require(bool(incus["profile_refs"]), "incus.profile_refs must not be empty")

    bdfs = profile.get("bdfs")
    require(isinstance(bdfs, dict), "bdfs must be an object")
    require({"contract_id", "contract_version", "namespace_ref", "manifest_digest",
             "workspace_mode"}.issubset(bdfs), "bdfs is missing required fields")
    require(set(bdfs).issubset({"contract_id", "contract_version", "namespace_ref",
                                "manifest_digest", "workspace_mode", "input_refs"}),
            "bdfs contains unsupported fields")
    for field in ("contract_id", "contract_version", "namespace_ref"):
        require(isinstance(bdfs.get(field), str) and bool(bdfs[field]),
                f"bdfs.{field} is required")
    require(isinstance(bdfs.get("manifest_digest"), str) and
            bool(SHA256.fullmatch(bdfs["manifest_digest"])),
            "bdfs.manifest_digest must be sha256:<64 lowercase hex>")
    require(bdfs.get("workspace_mode") in
            ("read-only", "copy-on-write", "ephemeral-writable"),
            "bdfs.workspace_mode is unsupported")
    inputs = bdfs.get("input_refs", [])
    require(isinstance(inputs, list) and all(isinstance(v, str) and v for v in inputs),
            "bdfs.input_refs must be an array of non-empty strings")
    require(len(inputs) == len(set(inputs)), "bdfs.input_refs must be unique")

    resources = profile.get("resources")
    require(isinstance(resources, dict), "resources must be an object")
    require(set(resources) == {"cpu", "memory_mib", "storage_gib", "timeout_seconds", "lease_seconds"},
            "resources must contain exactly the five bounded resource fields")
    bounds = {
        "cpu": (1, 256),
        "memory_mib": (256, 1048576),
        "storage_gib": (1, 65536),
        "timeout_seconds": (1, 86400),
        "lease_seconds": (1, 86400),
    }
    for field, (minimum, maximum) in bounds.items():
        value = resources.get(field)
        require(isinstance(value, int) and not isinstance(value, bool) and
                minimum <= value <= maximum,
                f"resources.{field} must be an integer in [{minimum}, {maximum}]")

    if "labels" in profile:
        labels = profile["labels"]
        require(isinstance(labels, dict) and all(
            isinstance(k, str) and isinstance(v, str) and len(v) <= 256
            for k, v in labels.items()), "labels must map strings to strings of at most 256 characters")

    return profile


def build_plan(profile: dict) -> dict:
    """Return a stable plan document; deliberately performs no allocation."""
    return {
        "plan_version": 1,
        "execution_state": "not_started",
        "side_effects": False,
        "profile_id": profile["profile_id"],
        "mode": "plan-only",
        "source": profile["source"],
        "incus_request": profile["incus"],
        "bdfs_request": profile["bdfs"],
        "resource_limits": profile["resources"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path, help="path to an execution profile JSON file")
    args = parser.parse_args()
    try:
        profile = json.loads(args.profile.read_text(encoding="utf-8"))
        plan = build_plan(validate_plan_profile(profile))
    except (OSError, json.JSONDecodeError, ProfileError) as exc:
        print(f"incus-bdfs-plan: error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(plan, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
