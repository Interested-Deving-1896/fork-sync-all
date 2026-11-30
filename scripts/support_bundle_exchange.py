#!/usr/bin/env python3
"""Offline-first support bundle hierarchy, platform adapter contracts and exchange intake/outtake.

No network access or provider mutation is performed by this module. Provider adapters
consume explicitly supplied fixture records until separately reviewed live adapters
are authorized and implemented.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

VERSION = "1.0"
DIGEST_RE = re.compile(r"^[a-f0-9]{64}$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,127}$")
PLATFORMS = {"github-actions", "gitlab-ci", "forgejo-actions", "gitea-actions", "codeberg-ci"}
OUTCOME_TYPES = {"validation", "finding", "annotation", "test-report", "remediation-proposal", "processing-receipt"}


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def safe_id(value: str, field: str) -> str:
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise ValueError(f"{field} must be a 3-128 character safe identifier")
    return value


def build_parent_manifest(parent_id: str, children: list[Mapping[str, Any]],
                          metadata: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Build a deterministic parent index over child manifests; child payloads remain separate."""
    safe_id(parent_id, "parent_id")
    seen: set[str] = set()
    entries = []
    for child in children:
        child_id = safe_id(str(child.get("bundle_id", "")), "child.bundle_id")
        if child_id == parent_id or child_id in seen:
            raise ValueError("duplicate, self-referencing, or cyclic child bundle id")
        seen.add(child_id)
        digest = child.get("sha256")
        if not isinstance(digest, str) or not DIGEST_RE.fullmatch(digest):
            raise ValueError(f"child {child_id} requires a SHA-256 digest")
        entries.append({
            "bundle_id": child_id,
            "kind": str(child.get("kind", "engine")),
            "sha256": digest,
            "status": str(child.get("status", "captured")),
            "platform": child.get("platform"),
            "revision": child.get("revision"),
            "run_id": child.get("run_id"),
            "artifact_id": child.get("artifact_id"),
        })
    entries.sort(key=lambda item: item["bundle_id"])
    return {
        "schema_version": "1.0",
        "bundle_id": parent_id,
        "bundle_kind": "parent",
        "created_at": utc_now(),
        "children": entries,
        "child_count": len(entries),
        "metadata": dict(metadata or {}),
    }


class PlatformArtifactAdapter:
    """Provider-neutral contract. Implementations must advertise capabilities explicitly."""
    platform: str

    def capabilities(self) -> dict[str, bool]:
        raise NotImplementedError

    def discover(self, fixture: Mapping[str, Any]) -> list[dict[str, Any]]:
        raise NotImplementedError

    def fetch(self, artifact_ref: str, fixture: Mapping[str, Any]) -> bytes:
        raise NotImplementedError

    def publish(self, payload: bytes, fixture: Mapping[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


class FixturePlatformAdapter(PlatformArtifactAdapter):
    """Deterministic test adapter; deliberately has no HTTP client or credentials."""
    def __init__(self, platform: str):
        if platform not in PLATFORMS:
            raise ValueError(f"unsupported platform: {platform}")
        self.platform = platform

    def capabilities(self) -> dict[str, bool]:
        return {
            "discover": True, "fetch": True, "publish": False,
            "read_only": True, "network_accessed": False, "mutation_enabled": False,
        }

    def discover(self, fixture: Mapping[str, Any]) -> list[dict[str, Any]]:
        records = fixture.get("artifacts", [])
        if not isinstance(records, list):
            raise ValueError("fixture.artifacts must be an array")
        result = []
        for item in records:
            if not isinstance(item, dict) or not item.get("artifact_id") or not item.get("name"):
                raise ValueError("malformed artifact fixture")
            result.append({
                "platform": self.platform,
                "artifact_id": str(item["artifact_id"]),
                "name": str(item["name"]),
                "run_id": str(item.get("run_id", "")),
                "revision": str(item.get("revision", "")),
                "expires_at": item.get("expires_at"),
                "download_available": bool(item.get("content_base64")),
            })
        return result

    def fetch(self, artifact_ref: str, fixture: Mapping[str, Any]) -> bytes:
        import base64
        for item in fixture.get("artifacts", []):
            if str(item.get("artifact_id")) == artifact_ref:
                if item.get("expires_at") and item["expires_at"] < utc_now():
                    raise ValueError("artifact expired")
                if not item.get("content_base64"):
                    raise ValueError("artifact inaccessible or content absent")
                try:
                    return base64.b64decode(item["content_base64"], validate=True)
                except Exception as exc:
                    raise ValueError("invalid fixture artifact encoding") from exc
        raise ValueError("artifact not found in supplied fixture")

    def publish(self, payload: bytes, fixture: Mapping[str, Any]) -> dict[str, Any]:
        raise PermissionError("fixture adapters are read-only; platform publishing is not enabled")


def make_exchange_envelope(direction: str, bundle: Mapping[str, Any],
                           source: Mapping[str, Any], destination: Mapping[str, Any] | None = None) -> dict[str, Any]:
    if direction not in {"intake", "outtake"}:
        raise ValueError("direction must be intake or outtake")
    digest = bundle.get("sha256")
    if not isinstance(digest, str) or not DIGEST_RE.fullmatch(digest):
        raise ValueError("bundle.sha256 must be a lowercase SHA-256 digest")
    platform = source.get("platform")
    if platform not in PLATFORMS:
        raise ValueError("source platform is unsupported")
    return {
        "schema_version": "1.0",
        "exchange_id": "fsa-exchange-" + uuid.uuid4().hex,
        "direction": direction,
        "created_at": utc_now(),
        "bundle": dict(bundle),
        "source": dict(source),
        "destination": dict(destination or {}),
        "provenance": {
            "platform": platform,
            "repository": source.get("repository"),
            "revision": source.get("revision"),
            "run_id": source.get("run_id"),
            "job_id": source.get("job_id"),
            "artifact_id": source.get("artifact_id"),
        },
    }


def inspect_zip_bytes(payload: bytes, max_bytes: int = 50 * 1024 * 1024,
                      max_entries: int = 512, max_uncompressed: int = 200 * 1024 * 1024) -> dict[str, Any]:
    if len(payload) > max_bytes:
        raise ValueError("bundle exceeds compressed size limit")
    import io
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile as exc:
        raise ValueError("invalid ZIP archive") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > max_entries:
            raise ValueError("bundle exceeds entry count limit")
        total = 0
        names: set[str] = set()
        for info in infos:
            path = PurePosixPath(info.filename)
            if path.is_absolute() or ".." in path.parts or "\\" in info.filename or "\x00" in info.filename:
                raise ValueError(f"unsafe archive path: {info.filename}")
            if info.filename in names:
                raise ValueError(f"duplicate archive entry: {info.filename}")
            names.add(info.filename)
            total += info.file_size
            if total > max_uncompressed:
                raise ValueError("bundle exceeds uncompressed size limit")
            if info.file_size and info.compress_size == 0:
                raise ValueError("invalid compressed entry")
            if info.compress_size and info.file_size / info.compress_size > 200:
                raise ValueError("suspicious compression ratio")
        bad = archive.testzip()
        if bad:
            raise ValueError(f"corrupt ZIP member: {bad}")
    return {"entries": len(infos), "uncompressed_bytes": total, "archive_sha256": sha256_bytes(payload)}


def intake_bundle(envelope: Mapping[str, Any], payload: bytes, quarantine: Path,
                  receipts: Path, max_bytes: int = 50 * 1024 * 1024) -> dict[str, Any]:
    """Quarantine bytes, verify integrity and issue an idempotent receipt; never extract."""
    exchange_id = safe_id(str(envelope.get("exchange_id", "")), "exchange_id")
    if envelope.get("schema_version") != "1.0" or envelope.get("direction") != "intake":
        raise ValueError("unsupported exchange envelope")
    expected = envelope.get("bundle", {}).get("sha256")
    actual = sha256_bytes(payload)
    if not isinstance(expected, str) or not DIGEST_RE.fullmatch(expected):
        raise ValueError("envelope bundle digest is missing or invalid")
    receipts.mkdir(parents=True, exist_ok=True)
    receipt_path = receipts / f"{exchange_id}.json"
    if receipt_path.exists():
        previous = json.loads(receipt_path.read_text())
        if previous.get("archive_sha256") == actual:
            return {**previous, "status": "duplicate"}
        raise ValueError("exchange_id replayed with different content")
    quarantine.mkdir(parents=True, exist_ok=True)
    quarantined = quarantine / f"{exchange_id}.zip"
    status = "quarantined"
    details: dict[str, Any] = {"archive_sha256": actual, "size": len(payload)}
    quarantined.write_bytes(payload)
    try:
        if len(payload) > max_bytes:
            raise ValueError("bundle exceeds compressed size limit")
        if actual != expected:
            raise ValueError("bundle digest mismatch")
        details.update(inspect_zip_bytes(payload, max_bytes=max_bytes))
        status = "accepted"
    except ValueError as exc:
        details["reason"] = str(exc)
        status = "rejected"
    receipt = {
        "schema_version": "1.0",
        "exchange_id": exchange_id,
        "direction": "intake",
        "status": status,
        "created_at": utc_now(),
        "quarantine_path": str(quarantined),
        **details,
    }
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    return receipt


_SECRET_FIELD = re.compile(r"(token|secret|password|authorization|private[_-]?key|api[_-]?key|access[_-]?key|cookie|credential|bearer)", re.I)


def redact_exchange_value(value: Any) -> Any:
    """Remove secret-bearing keys recursively before exchange records are persisted."""
    if isinstance(value, Mapping):
        return {str(key): redact_exchange_value(item) for key, item in value.items()
                if not _SECRET_FIELD.search(str(key))}
    if isinstance(value, list):
        return [redact_exchange_value(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def normalize_outcome(outcome: Mapping[str, Any], source: Mapping[str, Any],
                      bundle_sha256: str) -> dict[str, Any]:
    if outcome.get("type") not in OUTCOME_TYPES:
        raise ValueError("unsupported outcome type")
    if not DIGEST_RE.fullmatch(bundle_sha256):
        raise ValueError("source bundle digest is invalid")
    if source.get("platform") not in PLATFORMS:
        raise ValueError("outcome source platform is unsupported")
    return {
        "schema_version": "1.0",
        "outcome_id": str(outcome.get("outcome_id") or "fsa-outcome-" + uuid.uuid4().hex),
        "type": outcome["type"],
        "status": str(outcome.get("status", "observed")),
        "summary": str(outcome.get("summary", "")),
        "details": redact_exchange_value(dict(outcome.get("details", {}))),
        "source": redact_exchange_value(dict(source)),
        "source_bundle_sha256": bundle_sha256,
        "observed_at": str(outcome.get("observed_at") or utc_now()),
        "execution_authorized": False,
    }


def write_outtake(outcomes: list[Mapping[str, Any]], source: Mapping[str, Any],
                  bundle_sha256: str, output: Path) -> dict[str, Any]:
    normalized = [normalize_outcome(item, source, bundle_sha256) for item in outcomes]
    document = {
        "schema_version": "1.0",
        "exchange_id": "fsa-exchange-" + uuid.uuid4().hex,
        "direction": "outtake",
        "created_at": utc_now(),
        "source": redact_exchange_value(dict(source)),
        "source_bundle_sha256": bundle_sha256,
        "outcomes": normalized,
        "submission": {"status": "prepared", "provider_write_performed": False},
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
    return document


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    inspect = sub.add_parser("inspect")
    inspect.add_argument("archive", type=Path)
    parent = sub.add_parser("parent")
    parent.add_argument("input", type=Path)
    parent.add_argument("--output", type=Path, required=True)
    intake = sub.add_parser("intake")
    intake.add_argument("envelope", type=Path)
    intake.add_argument("archive", type=Path)
    intake.add_argument("--quarantine", type=Path, required=True)
    intake.add_argument("--receipts", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "inspect":
            result = inspect_zip_bytes(args.archive.read_bytes())
        elif args.command == "parent":
            data = json.loads(args.input.read_text())
            result = build_parent_manifest(data["bundle_id"], data.get("children", []), data.get("metadata"))
            args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        else:
            result = intake_bundle(json.loads(args.envelope.read_text()), args.archive.read_bytes(),
                                   args.quarantine, args.receipts)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result.get("status") not in {"rejected"} else 1
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
