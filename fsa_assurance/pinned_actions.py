"""Offline pinned-action reference assessment; never rewrites workflows or authorizes execution."""
from __future__ import annotations

import re
from typing import Any

_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")


def assess_action_reference(uses: Any) -> dict[str, str]:
    """Classify one workflow 'uses' reference without network or filesystem access.

    Local actions are deliberately unverified: their source must be inspected at
    the exact workflow commit. Remote GitHub Actions require a full commit SHA;
    container images require a sha256 digest. Tags and branches are mutable.
    """
    if not isinstance(uses, str) or not uses or uses.strip() != uses or any(c.isspace() for c in uses):
        return {"kind": "unknown", "status": "invalid", "reason": "malformed_uses_reference"}

    if uses.startswith("./"):
        return {
            "kind": "local_action",
            "status": "unverified",
            "reason": "local_action_source_requires_exact_commit_inspection",
        }

    if uses.startswith("docker://"):
        image_ref = uses[len("docker://"):]
        if "@" not in image_ref:
            return {"kind": "container_image", "status": "unpinned", "reason": "container_image_digest_missing"}
        image, digest = image_ref.rsplit("@", 1)
        if not image or not _SHA256.fullmatch(digest):
            return {"kind": "container_image", "status": "invalid", "reason": "invalid_container_image_digest"}
        return {"kind": "container_image", "status": "pinned", "reason": "immutable_sha256_digest"}

    if uses.count("@") != 1:
        return {"kind": "github_action", "status": "invalid", "reason": "missing_or_ambiguous_action_ref"}
    action_path, revision = uses.rsplit("@", 1)
    segments = action_path.split("/")
    if len(segments) < 2 or any(not part or part in (".", "..") for part in segments):
        return {"kind": "github_action", "status": "invalid", "reason": "invalid_action_path"}
    if not revision:
        return {"kind": "github_action", "status": "invalid", "reason": "empty_action_ref"}
    if _SHA40.fullmatch(revision):
        return {"kind": "github_action", "status": "pinned", "reason": "immutable_full_commit_sha"}
    return {"kind": "github_action", "status": "unpinned", "reason": "mutable_or_abbreviated_action_ref"}
