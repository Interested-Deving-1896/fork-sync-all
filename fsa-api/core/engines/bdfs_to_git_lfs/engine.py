#!/usr/bin/env python3
"""Offline-only BDFS artifact admission and Git LFS pointer planner.

This module intentionally has no network client, credential handling, or upload path.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, sys
from pathlib import Path

HEX64 = re.compile(r"^[0-9a-f]{64}$")
MAX_BYTES = 2 * 1024 * 1024 * 1024  # conservative local policy ceiling; provider limits must be discovered separately

class AdmissionError(ValueError):
    pass

def sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size

def validate_and_plan(request: dict, artifact_root: Path) -> dict:
    if not isinstance(request, dict) or request.get("schema_version") != "1.0.0":
        raise AdmissionError("unsupported or missing request schema_version")
    required = ("artifact_id", "manifest_sha256", "source", "provenance", "verification", "destination", "artifact")
    missing = [key for key in required if key not in request]
    if missing:
        raise AdmissionError("missing required fields: " + ", ".join(missing))
    if not isinstance(request["artifact_id"], str) or not request["artifact_id"].strip():
        raise AdmissionError("artifact_id must be a non-empty canonical BDFS identifier")
    if not HEX64.fullmatch(str(request["manifest_sha256"])):
        raise AdmissionError("manifest_sha256 must be lowercase SHA-256")
    source = request["source"]
    if not isinstance(source, dict) or not all(isinstance(source.get(k), str) and source[k] for k in ("repository", "commit", "tree")):
        raise AdmissionError("source must bind repository, exact commit and tree")
    if not re.fullmatch(r"[0-9a-f]{40,64}", source["commit"]) or not re.fullmatch(r"[0-9a-f]{40,64}", source["tree"]):
        raise AdmissionError("source commit/tree must be immutable Git object IDs")
    provenance = request["provenance"]
    if not isinstance(provenance, dict) or not all(isinstance(provenance.get(k), str) and provenance[k] for k in ("recipe_sha256", "toolchain", "build_id")):
        raise AdmissionError("incomplete recipe/toolchain/build provenance")
    if not HEX64.fullmatch(provenance["recipe_sha256"]):
        raise AdmissionError("recipe_sha256 must be lowercase SHA-256")
    verification = request["verification"]
    if not isinstance(verification, dict) or verification.get("status") != "verified" or not isinstance(verification.get("evidence_refs"), list) or not verification["evidence_refs"]:
        raise AdmissionError("artifact must be verified with non-empty evidence_refs")
    destination = request["destination"]
    if not isinstance(destination, dict) or not all(isinstance(destination.get(k), str) and destination[k] for k in ("repository", "path")):
        raise AdmissionError("destination repository and path are required")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", destination["repository"]):
        raise AdmissionError("destination repository must be owner/name")
    rel = Path(destination["path"])
    if rel.is_absolute() or ".." in rel.parts or not rel.parts or any(part in ("", ".") for part in rel.parts):
        raise AdmissionError("destination path must be a safe relative path")
    artifact = request["artifact"]
    if not isinstance(artifact, dict) or not isinstance(artifact.get("path"), str):
        raise AdmissionError("artifact.path is required")
    source_rel = Path(artifact["path"])
    if source_rel.is_absolute() or ".." in source_rel.parts:
        raise AdmissionError("artifact path must be relative and traversal-free")
    root = artifact_root.resolve(strict=True)
    candidate = root / source_rel
    # Reject symlinks in every component, including the final file.
    cursor = root
    for part in source_rel.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise AdmissionError("symlinks are not admitted")
    resolved = candidate.resolve(strict=True)
    if root not in resolved.parents or not resolved.is_file():
        raise AdmissionError("artifact must resolve to a regular file beneath artifact_root")
    actual_oid, actual_size = sha256_file(resolved)
    expected_oid, expected_size = artifact.get("sha256"), artifact.get("size_bytes")
    if not isinstance(expected_oid, str) or not HEX64.fullmatch(expected_oid):
        raise AdmissionError("artifact.sha256 must be lowercase SHA-256")
    if not isinstance(expected_size, int) or isinstance(expected_size, bool) or expected_size <= 0:
        raise AdmissionError("artifact.size_bytes must be a positive integer")
    if actual_oid != expected_oid or actual_size != expected_size:
        raise AdmissionError("artifact bytes do not match declared SHA-256/size")
    if actual_size > MAX_BYTES:
        raise AdmissionError("artifact exceeds local 2 GiB admission ceiling")
    pointer = "version https://git-lfs.github.com/spec/v1\n" + f"oid sha256:{actual_oid}\nsize {actual_size}\n"
    return {
        "schema_version": "1.0.0",
        "mode": "plan-only",
        "publication_enabled": False,
        "artifact_id": request["artifact_id"],
        "manifest_sha256": request["manifest_sha256"],
        "source": source,
        "provenance": provenance,
        "verification_evidence_refs": verification["evidence_refs"],
        "destination": destination,
        "lfs_oid": "sha256:" + actual_oid,
        "size_bytes": actual_size,
        "pointer": pointer,
        "provider_quota_evidence": "not-inspected",
        "publication_status": "blocked-not-authorized",
        "decision": "plan-only-review-required",
        "writes_performed": 0,
        "limitations": [
            "No provider capability/quota lookup was performed.",
            "No credentials, network requests, uploads, Git commits, billing changes or deletion are supported."
        ]
    }

def self_test() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        payload = root / "sample.bdfs"
        payload.write_bytes(b"synthetic BDFS artifact")
        oid, size = sha256_file(payload)
        request = {
            "schema_version": "1.0.0", "artifact_id": "bdfs:sha256:" + "a" * 64,
            "manifest_sha256": "b" * 64,
            "source": {"repository": "owner/source", "commit": "c" * 40, "tree": "d" * 40},
            "provenance": {"recipe_sha256": "e" * 64, "toolchain": "synthetic-toolchain-1", "build_id": "fixture-001"},
            "verification": {"status": "verified", "evidence_refs": ["fixture://verification/001"]},
            "destination": {"repository": "owner/destination", "path": "bdfs/artifacts/sample.bdfs"},
            "artifact": {"path": "sample.bdfs", "sha256": oid, "size_bytes": size}
        }
        plan = validate_and_plan(request, root)
        assert plan["writes_performed"] == 0 and plan["publication_enabled"] is False
        assert plan["publication_status"] == "blocked-not-authorized"
        assert plan["decision"] == "plan-only-review-required"
        assert f"oid sha256:{oid}" in plan["pointer"] and f"size {size}" in plan["pointer"]
        tampered = dict(request, artifact=dict(request["artifact"], sha256="0" * 64))
        try:
            validate_and_plan(tampered, root)
        except AdmissionError:
            pass
        else:
            raise AssertionError("tampered artifact was admitted")
        unverified = dict(request, verification={"status": "not-yet-verified", "evidence_refs": []})
        try:
            validate_and_plan(unverified, root)
        except AdmissionError:
            pass
        else:
            raise AssertionError("unverified artifact was admitted")
        traversal = dict(request, destination={"repository": "owner/destination", "path": "../escape"})
        try:
            validate_and_plan(traversal, root)
        except AdmissionError:
            pass
        else:
            raise AssertionError("traversal path was admitted")
    print("PASS: valid plan, pointer integrity, tamper, unverified and traversal denial")

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--request", type=Path)
    parser.add_argument("--artifact-root", type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not args.request or not args.artifact_root:
        parser.error("--request and --artifact-root are required unless --self-test is used")
    try:
        request = json.loads(args.request.read_text(encoding="utf-8"))
        plan = validate_and_plan(request, args.artifact_root)
    except (OSError, json.JSONDecodeError, AdmissionError) as exc:
        print(json.dumps({"ok": False, "error": str(exc), "writes_performed": 0}, sort_keys=True))
        return 2
    print(json.dumps({"ok": True, "plan": plan}, sort_keys=True, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
