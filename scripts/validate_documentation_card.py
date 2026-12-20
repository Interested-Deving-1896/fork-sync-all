#!/usr/bin/env python3
"""Validate an FSA Documentation Card using only the Python standard library.

This is a deliberately conservative offline structural/privacy guard. Full
JSON Schema validation may be performed by downstream tooling, but this script
does not fetch schemas, contact providers, or publish artifacts.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

SHA1 = re.compile(r"^[0-9a-f]{40}$")
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
FORBIDDEN_KEY_FRAGMENTS = ("token", "secret", "password", "email", "private", "oauth", "credential")


def fail(message: str) -> None:
    raise ValueError(message)


def validate(card: dict) -> None:
    required = {"schema_version", "card_id", "kind", "title", "summary", "source", "facts", "presentation", "policy"}
    if not isinstance(card, dict) or set(card) != required:
        fail("card must contain exactly the documented top-level fields")
    if card["schema_version"] != "fsa-documentation-card-v1":
        fail("unsupported schema_version")
    if not isinstance(card["card_id"], str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,79}", card["card_id"]):
        fail("invalid card_id")
    allowed_kinds = {"repository_overview", "architecture", "build_validation", "documentation_index", "project_activity"}
    if not isinstance(card["kind"], str) or card["kind"] not in allowed_kinds:
        fail("unsupported card kind")
    if not isinstance(card["title"], str) or not 1 <= len(card["title"]) <= 120:
        fail("title must contain 1..120 characters")
    if not isinstance(card["summary"], str) or len(card["summary"]) > 500:
        fail("summary must be a string of at most 500 characters")

    source = card["source"]
    if not isinstance(source, dict) or set(source) != {"repository", "revision", "collected_at"}:
        fail("source must contain exactly repository, revision, collected_at")
    if not isinstance(source["repository"], str) or not REPO.fullmatch(source["repository"]):
        fail("source.repository must be owner/name")
    if not isinstance(source["revision"], str) or not SHA1.fullmatch(source["revision"]):
        fail("source.revision must be a full lowercase commit SHA")
    if not isinstance(source["collected_at"], str):
        fail("source.collected_at must be an ISO-8601 timestamp")
    try:
        collected_at = datetime.fromisoformat(source["collected_at"].replace("Z", "+00:00"))
        if collected_at.tzinfo is None:
            fail("source.collected_at must include a timezone")
    except ValueError:
        fail("source.collected_at must be an ISO-8601 timestamp with timezone")

    facts = card["facts"]
    if not isinstance(facts, list) or not 1 <= len(facts) <= 100:
        fail("facts must contain 1..100 entries")
    allowed_evidence = {"public_repository_metadata", "checked_in_documentation", "public_ci_summary", "public_release_metadata"}
    for index, fact in enumerate(facts):
        expected = {"key", "value", "source_path", "source_revision", "evidence_class"}
        if not isinstance(fact, dict) or set(fact) != expected:
            fail(f"facts[{index}] has an invalid field set")
        key = fact["key"]
        if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_.-]{1,79}", key):
            fail(f"facts[{index}].key is invalid")
        if any(part in key.lower() for part in FORBIDDEN_KEY_FRAGMENTS):
            fail(f"facts[{index}] uses a prohibited sensitive-data key")
        value = fact["value"]
        if isinstance(value, (dict, list)) or not isinstance(value, (str, int, float, bool)):
            fail(f"facts[{index}].value must be a scalar")
        if isinstance(value, str) and len(value) > 2000:
            fail(f"facts[{index}].value is too long")
        if not isinstance(fact["source_path"], str) or not fact["source_path"] or len(fact["source_path"]) > 240:
            fail(f"facts[{index}].source_path is invalid")
        if not isinstance(fact["source_revision"], str) or not SHA1.fullmatch(fact["source_revision"]):
            fail(f"facts[{index}].source_revision must be a full lowercase commit SHA")
        if not isinstance(fact["evidence_class"], str) or fact["evidence_class"] not in allowed_evidence:
            fail(f"facts[{index}].evidence_class is not allowlisted")

    presentation = card["presentation"]
    if not isinstance(presentation, dict) or set(presentation) != {"format", "text_fallback", "alt_text"}:
        fail("presentation has an invalid field set")
    if not isinstance(presentation["format"], str) or presentation["format"] not in {"markdown", "html", "svg"}:
        fail("unsupported presentation format")
    for field, limit in (("text_fallback", 2000), ("alt_text", 300)):
        if not isinstance(presentation[field], str) or not 1 <= len(presentation[field]) <= limit:
            fail(f"presentation.{field} must contain 1..{limit} characters")

    policy = card["policy"]
    expected_policy = {"visibility", "private_data_included", "credentials_included", "contributor_profile", "publication_enabled"}
    if not isinstance(policy, dict) or set(policy) != expected_policy:
        fail("policy has an invalid field set")
    if policy != {
        "visibility": "public",
        "private_data_included": False,
        "credentials_included": False,
        "contributor_profile": False,
        "publication_enabled": False,
    }:
        fail("only public, non-personal, credential-free, preview-only cards are accepted")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("card", type=Path, help="path to a documentation-card JSON file")
    args = parser.parse_args()
    try:
        card = json.loads(args.card.read_text(encoding="utf-8"))
        validate(card)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"invalid documentation card: {exc}", file=sys.stderr)
        return 1
    print(f"valid documentation card: {args.card}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
