#!/usr/bin/env python3
"""Compare captured Git ref maps using typed SHA-256 content-integrity evidence.

Offline comparator for registered imports and mirror observations. It hashes a
canonical ref-map manifest, not Git objects or repository file contents.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fsa-api" / "uaa"))
from lib.content_digest import digest_json

OBJECT_ID_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$", re.IGNORECASE)
REF_RE = re.compile(r"^refs/(?:heads|tags)/[A-Za-z0-9._/-]+$")
IDENTITY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*)+$")
SUBJECT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,255}$")
OBJECT_TYPES = {"commit", "tag", "tree", "blob"}


class RefIntegrityError(ValueError):
    """Raised when a captured ref-map observation is invalid."""


def valid_ref_name(value: Any) -> bool:
    if not isinstance(value, str) or not REF_RE.fullmatch(value):
        return False
    if value.endswith("/") or "\\" in value or "@{" in value or ".." in value:
        return False
    parts = value.split("/")
    return all(
        part not in ("", ".", "..") and not part.startswith(".")
        and not part.endswith(".") and not part.endswith(".lock")
        for part in parts
    )


def normalize_side(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {"provider", "repository", "refs"}:
        raise RefIntegrityError(f"{label} must contain exactly provider, repository, and refs")
    provider, repository, refs = value["provider"], value["repository"], value["refs"]
    if not isinstance(provider, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", provider):
        raise RefIntegrityError(f"{label}.provider must be a lowercase provider identifier")
    if not isinstance(repository, str) or not IDENTITY_RE.fullmatch(repository):
        raise RefIntegrityError(f"{label}.repository must be a credential-free namespace/repository identity")
    if not isinstance(refs, list) or not refs:
        raise RefIntegrityError(f"{label}.refs must be a non-empty array")
    normalized = []
    seen = set()
    for index, ref in enumerate(refs):
        if not isinstance(ref, dict):
            raise RefIntegrityError(f"{label}.refs[{index}] must be an object")
        allowed = {"name", "object_id", "object_type", "peeled_object_id"}
        if not {"name", "object_id", "object_type"}.issubset(ref) or not set(ref).issubset(allowed):
            raise RefIntegrityError(f"{label}.refs[{index}] has missing or unexpected fields")
        name, object_id, object_type = ref["name"], ref["object_id"], ref["object_type"]
        if not valid_ref_name(name):
            raise RefIntegrityError(f"{label}.refs[{index}].name is not a safe fully-qualified head/tag ref")
        if name in seen:
            raise RefIntegrityError(f"{label} contains duplicate ref {name!r}")
        seen.add(name)
        if not isinstance(object_id, str) or not OBJECT_ID_RE.fullmatch(object_id):
            raise RefIntegrityError(f"{label}.refs[{index}].object_id must be an exact Git object ID")
        if not isinstance(object_type, str) or object_type not in OBJECT_TYPES:
            raise RefIntegrityError(f"{label}.refs[{index}].object_type is invalid")
        item = {"name": name, "object_id": object_id.lower(), "object_type": object_type}
        peeled = ref.get("peeled_object_id")
        if peeled is not None:
            if not isinstance(peeled, str) or not OBJECT_ID_RE.fullmatch(peeled):
                raise RefIntegrityError(f"{label}.refs[{index}].peeled_object_id is invalid")
            item["peeled_object_id"] = peeled.lower()
        normalized.append(item)
    normalized.sort(key=lambda item: item["name"])
    return {"provider": provider, "repository": repository, "refs": normalized}


def compare_ref_maps(document: Any) -> dict[str, Any]:
    if not isinstance(document, dict) or document.get("schema_version") != "1.0":
        raise RefIntegrityError("input must be a schema_version 1.0 object")
    if set(document) != {"schema_version", "comparison_subject", "canonical", "observed"}:
        raise RefIntegrityError("input must contain exactly schema_version, comparison_subject, canonical, and observed")
    subject = document["comparison_subject"]
    if not isinstance(subject, str) or not SUBJECT_RE.fullmatch(subject):
        raise RefIntegrityError("comparison_subject must be a safe non-empty identifier")
    canonical = normalize_side(document["canonical"], "canonical")
    observed = normalize_side(document["observed"], "observed")
    canonical_refs = {item["name"]: item for item in canonical["refs"]}
    observed_refs = {item["name"]: item for item in observed["refs"]}
    canonical_digest = digest_json(
        {"schema_version": "1.0", "refs": canonical["refs"]},
        scope="manifest", subject=f"{subject}:canonical-ref-map",
    )
    observed_digest = digest_json(
        {"schema_version": "1.0", "refs": observed["refs"]},
        scope="manifest", subject=f"{subject}:observed-ref-map",
    )
    missing = sorted(set(canonical_refs) - set(observed_refs))
    extra = sorted(set(observed_refs) - set(canonical_refs))
    object_id_mismatches = []
    object_type_mismatches = []
    for name in sorted(set(canonical_refs) & set(observed_refs)):
        left, right = canonical_refs[name], observed_refs[name]
        if left["object_id"] != right["object_id"] or left.get("peeled_object_id") != right.get("peeled_object_id"):
            object_id_mismatches.append({
                "name": name,
                "canonical_object_id": left["object_id"],
                "observed_object_id": right["object_id"],
                "canonical_peeled_object_id": left.get("peeled_object_id"),
                "observed_peeled_object_id": right.get("peeled_object_id"),
            })
        if left["object_type"] != right["object_type"]:
            object_type_mismatches.append({"name": name, "canonical": left["object_type"], "observed": right["object_type"]})
    matched = canonical_digest["value"] == observed_digest["value"]
    return {
        "schema_version": "1.0",
        "operation": "git-ref-map.integrity-compare",
        "comparison_subject": subject,
        "status": "matched" if matched else "needs_review",
        "execution_enabled": False,
        "network_accessed": False,
        "mutations_performed": False,
        "canonical": {"provider": canonical["provider"], "repository": canonical["repository"], "ref_count": len(canonical["refs"]), "digest": canonical_digest},
        "observed": {"provider": observed["provider"], "repository": observed["repository"], "ref_count": len(observed["refs"]), "digest": observed_digest},
        "ref_differences": {
            "missing_from_observed": missing,
            "extra_in_observed": extra,
            "object_id_mismatches": object_id_mismatches,
            "object_type_mismatches": object_type_mismatches,
        },
        "interpretation": "This compares a canonicalized ref-name/object-ID manifest only; it does not hash Git objects or prove repository content, authenticity, provenance, or authority.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Captured canonical/observed ref-map JSON")
    parser.add_argument("--output", help="Optional report path")
    args = parser.parse_args()
    try:
        document = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = compare_ref_maps(document)
    except (OSError, json.JSONDecodeError, RefIntegrityError) as exc:
        print(f"git-ref-integrity: rejected: {exc}", file=sys.stderr)
        return 1
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if report["status"] == "matched" else 2


if __name__ == "__main__":
    raise SystemExit(main())
