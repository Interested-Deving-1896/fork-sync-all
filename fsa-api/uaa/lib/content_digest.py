#!/usr/bin/env python3
"""Provider-neutral, deterministic SHA-256 content-integrity primitives.

This module hashes content only. It does not establish authenticity, provenance,
authorization, ownership, license compliance, or trust. Callers must exclude
credentials and secret values before constructing any payload or manifest.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Iterable

SCHEMA_VERSION = "1.0"
ALGORITHM = "sha-256"
ENCODING = "hex-lower"
RAW_CANONICALIZATION = "raw-bytes-v1"
JSON_CANONICALIZATION = "json-c14n-v1"
DEFAULT_CHUNK_SIZE = 1024 * 1024
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
SCOPES = frozenset({
    "file", "blob", "chunk", "tree", "manifest", "archive",
    "package", "import-payload", "artifact",
})


class DigestError(ValueError):
    """Raised when digest metadata or canonical input is invalid."""


def _require_scope(scope: str) -> None:
    if not isinstance(scope, str) or scope not in SCOPES:
        raise DigestError(f"unsupported digest scope: {scope!r}")


def _require_subject(subject: str) -> None:
    if not isinstance(subject, str) or not subject.strip():
        raise DigestError("subject must be a non-empty string")


def sha256_stream(stream: BinaryIO, chunk_size: int = DEFAULT_CHUNK_SIZE) -> tuple[str, int]:
    """Return lowercase SHA-256 and byte count using bounded-memory reads."""
    if not isinstance(chunk_size, int) or isinstance(chunk_size, bool) or chunk_size <= 0:
        raise DigestError("chunk_size must be a positive integer")
    digest = hashlib.sha256()
    size = 0
    while True:
        block = stream.read(chunk_size)
        if not block:
            break
        if not isinstance(block, bytes):
            raise DigestError("stream must be opened in binary mode")
        digest.update(block)
        size += len(block)
    return digest.hexdigest(), size


def _validate_canonical_json_value(value: Any, path: str = "$") -> None:
    """Restrict JSON values to a portable cross-language canonical subset."""
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise DigestError(f"{path} contains invalid Unicode") from exc
        return
    if isinstance(value, int):
        if abs(value) > 9007199254740991:
            raise DigestError(f"{path} integer exceeds the interoperable safe range")
        return
    if isinstance(value, float):
        raise DigestError(f"{path} floating-point values are not supported by json-c14n-v1")
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_canonical_json_value(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str) or not key.isascii():
                raise DigestError(f"{path} object keys must be ASCII strings")
            _validate_canonical_json_value(item, f"{path}.{key}")
        return
    raise DigestError(f"{path} contains an unsupported JSON value type")


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize the portable JSON subset as UTF-8, sorted keys, compact, no newline."""
    _validate_canonical_json_value(value)
    try:
        rendered = json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise DigestError(f"value is not canonical JSON data: {exc}") from exc
    return rendered.encode("utf-8")


def normalize_manifest_path(value: str) -> str:
    """Validate a relative POSIX path without resolving it against a host OS."""
    if not isinstance(value, str) or not value or "\x00" in value:
        raise DigestError("manifest path must be a non-empty string")
    if "\\" in value or value.startswith("/"):
        raise DigestError(f"manifest path must be relative POSIX form: {value!r}")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise DigestError(f"manifest path is not normalized: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute():
        raise DigestError(f"manifest path must be relative: {value!r}")
    return path.as_posix()


def canonical_manifest_bytes(entries: Iterable[dict[str, Any]]) -> bytes:
    """Canonicalize an explicit manifest entry set using path ordering.

    Each entry must be a JSON object with a unique normalized `path`. The caller
    chooses the exact metadata fields included in each entry; host-specific
    incidental metadata must not be added implicitly.
    """
    if isinstance(entries, (str, bytes, dict)):
        raise DigestError("manifest entries must be an iterable of objects")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    try:
        iterator = iter(entries)
    except TypeError as exc:
        raise DigestError("manifest entries must be iterable") from exc
    for index, entry in enumerate(iterator):
        if not isinstance(entry, dict):
            raise DigestError(f"manifest entry {index} must be an object")
        if "path" not in entry:
            raise DigestError(f"manifest entry {index} is missing path")
        path = normalize_manifest_path(entry["path"])
        if path in seen:
            raise DigestError(f"duplicate manifest path: {path!r}")
        seen.add(path)
        item = dict(entry)
        item["path"] = path
        canonical_json_bytes(item)
        normalized.append(item)
    normalized.sort(key=lambda item: item["path"])
    return canonical_json_bytes({"schema_version": SCHEMA_VERSION, "entries": normalized})


def make_digest_record(
    digest: str, *, scope: str, subject: str, canonicalization: str,
    size_bytes: int | None = None,
) -> dict[str, Any]:
    """Build a fully typed SHA-256 record; never infer missing metadata."""
    _require_scope(scope)
    _require_subject(subject)
    if not isinstance(digest, str) or not DIGEST_RE.fullmatch(digest):
        raise DigestError("digest must be 64 lowercase hexadecimal characters")
    if canonicalization not in (RAW_CANONICALIZATION, JSON_CANONICALIZATION):
        raise DigestError(f"unsupported canonicalization: {canonicalization!r}")
    if size_bytes is not None and (
        not isinstance(size_bytes, int) or isinstance(size_bytes, bool) or size_bytes < 0
    ):
        raise DigestError("size_bytes must be a non-negative integer")
    record: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "algorithm": ALGORITHM,
        "encoding": ENCODING,
        "scope": scope,
        "canonicalization": canonicalization,
        "subject": subject,
        "value": digest,
    }
    if size_bytes is not None:
        record["size_bytes"] = size_bytes
    return record


def digest_bytes(
    content: bytes, *, scope: str, subject: str,
    canonicalization: str = RAW_CANONICALIZATION,
) -> dict[str, Any]:
    if not isinstance(content, bytes):
        raise DigestError("content must be bytes")
    if canonicalization != RAW_CANONICALIZATION:
        raise DigestError("digest_bytes accepts raw bytes; canonicalize structured data first")
    return make_digest_record(
        hashlib.sha256(content).hexdigest(), scope=scope, subject=subject,
        canonicalization=canonicalization, size_bytes=len(content),
    )


def digest_file(
    path: str | Path, *, subject: str | None = None, scope: str = "file",
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> dict[str, Any]:
    file_path = Path(path)
    with file_path.open("rb") as stream:
        digest, size = sha256_stream(stream, chunk_size)
    return make_digest_record(
        digest, scope=scope, subject=file_path.as_posix() if subject is None else subject,
        canonicalization=RAW_CANONICALIZATION, size_bytes=size,
    )


def digest_json(value: Any, *, scope: str, subject: str) -> dict[str, Any]:
    """Digest canonical JSON using the versioned JSON canonicalization contract."""
    payload = canonical_json_bytes(value)
    return make_digest_record(
        hashlib.sha256(payload).hexdigest(), scope=scope, subject=subject,
        canonicalization=JSON_CANONICALIZATION, size_bytes=len(payload),
    )


def digest_manifest(entries: Iterable[dict[str, Any]], *, subject: str) -> dict[str, Any]:
    payload = canonical_manifest_bytes(entries)
    return make_digest_record(
        hashlib.sha256(payload).hexdigest(), scope="manifest", subject=subject,
        canonicalization=JSON_CANONICALIZATION, size_bytes=len(payload),
    )


def verify_digest_record(
    record: Any, actual_digest: str, *, scope: str, subject: str,
    canonicalization: str,
) -> bool:
    """Verify exact typed metadata and value; malformed/legacy records fail closed."""
    if not isinstance(record, dict):
        return False
    required = {"schema_version", "algorithm", "encoding", "scope",
                "canonicalization", "subject", "value"}
    allowed = required | {"size_bytes"}
    if not required.issubset(record) or not set(record).issubset(allowed):
        return False
    try:
        expected = make_digest_record(
            record.get("value"), scope=scope, subject=subject,
            canonicalization=canonicalization, size_bytes=record.get("size_bytes"),
        )
    except DigestError:
        return False
    if any(record.get(key) != expected.get(key) for key in required):
        return False
    if "size_bytes" in record and record.get("size_bytes") != expected.get("size_bytes"):
        return False
    return (
        isinstance(actual_digest, str)
        and DIGEST_RE.fullmatch(actual_digest) is not None
        and actual_digest == expected["value"]
    )
