# SPDX-License-Identifier: GPL-2.0-or-later
"""Regression tests for FSA xnulinux evidence reconciliation."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/xnulinux/reconcile-evidence.py"
SPEC = importlib.util.spec_from_file_location("fsa_xnulinux_reconcile", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

XNU_SHA = "1" * 40
PROFILE_DIGEST = "a" * 64
ARTIFACT_DIGEST = "b" * 64


def check(commit: str, name: str) -> dict:
    return {"name": name, "status": "completed", "conclusion": "success", "head_sha": commit}


def profile_evidence(source_revision: str = XNU_SHA, state: str = "buildable") -> dict:
    document = {
        "schema_version": "1.0.0",
        "profile_id": "test-profile",
        "host": {"kernel_release": "test-kernel", "os": "Linux", "kernel_headers": "/headers"},
        "cpu": {"architecture": "aarch64", "endianness": "little", "features": ["FEAT_PAuth"]},
        "memory": {"total_bytes": 17179869184, "xnu_reserved_bytes": 8589934592},
        "xnulinux": {
            "source_revision": source_revision,
            "required_cpu_features": ["FEAT_PAuth"],
            "required_page_size_bytes": 4096,
        },
        "qualification": {"state": state, "observed_at": "2026-12-02T00:00:00Z", "evidence": []},
    }
    raw = json.dumps(document, sort_keys=True, separators=(",", ":"))
    return {
        "profile_json": raw,
        "profile_digest": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
    }


def valid_manifest() -> dict:
    profile = profile_evidence()
    return {
        "operation_id": "xnulinux-ci-test-0001",
        "repositories": {
            "xnulinux": {"commit": XNU_SHA, "checks": [check(XNU_SHA, "preflight")]},
            "bdfs": {
                "commit": "2" * 40,
                "checks": [check("2" * 40, "schema")],
                "profile": profile,
            },
            "kport": {
                "commit": "3" * 40,
                "checks": [check("3" * 40, "profile-gate")],
                "artifact": {
                    "source_revision": XNU_SHA,
                    "profile_digest": profile["profile_digest"],
                    "kernel_release": "test-kernel",
                    "artifact_digest": ARTIFACT_DIGEST,
                },
            },
        },
    }


class ReconcileEvidenceTests(unittest.TestCase):
    def test_consistent_bdfs_schema_evidence_passes(self) -> None:
        self.assertEqual(MODULE.reconcile(valid_manifest()), [])

    def test_accepts_sha256_native_commit_ids(self) -> None:
        manifest = valid_manifest()
        commits = {"xnulinux": "a" * 64, "bdfs": "b" * 64, "kport": "c" * 64}
        for name, commit in commits.items():
            manifest["repositories"][name]["commit"] = commit
            for required_check in manifest["repositories"][name]["checks"]:
                required_check["head_sha"] = commit
        sha256_profile = profile_evidence(commits["xnulinux"])
        manifest["repositories"]["bdfs"]["profile"] = sha256_profile
        manifest["repositories"]["kport"]["artifact"]["source_revision"] = commits["xnulinux"]
        manifest["repositories"]["kport"]["artifact"]["profile_digest"] = sha256_profile["profile_digest"]
        self.assertEqual(MODULE.reconcile(manifest), [])

    def test_stale_profile_source_is_rejected(self) -> None:
        manifest = valid_manifest()
        manifest["repositories"]["bdfs"]["profile"] = profile_evidence("4" * 40)
        self.assertTrue(any("source_revision" in error for error in MODULE.reconcile(manifest)))

    def test_candidate_profile_is_rejected(self) -> None:
        manifest = valid_manifest()
        manifest["repositories"]["bdfs"]["profile"] = profile_evidence(state="candidate")
        self.assertTrue(any("not build-qualified" in error for error in MODULE.reconcile(manifest)))

    def test_failed_check_blocks_reconciliation(self) -> None:
        manifest = valid_manifest()
        manifest["repositories"]["kport"]["checks"][0]["conclusion"] = "failure"
        self.assertTrue(any("completed, successful" in error for error in MODULE.reconcile(manifest)))

    def test_stale_check_head_blocks_reconciliation(self) -> None:
        manifest = valid_manifest()
        manifest["repositories"]["xnulinux"]["checks"][0]["head_sha"] = "9" * 40
        self.assertTrue(any("exact repository commit" in error for error in MODULE.reconcile(manifest)))

    def test_profile_digest_is_verified_against_exact_json_bytes(self) -> None:
        manifest = valid_manifest()
        manifest["repositories"]["bdfs"]["profile"]["profile_digest"] = "c" * 64
        self.assertTrue(any("does not match" in error for error in MODULE.reconcile(manifest)))

    def test_artifact_profile_digest_mismatch_is_rejected(self) -> None:
        manifest = valid_manifest()
        manifest["repositories"]["kport"]["artifact"]["profile_digest"] = "c" * 64
        self.assertTrue(any("not built against" in error for error in MODULE.reconcile(manifest)))


if __name__ == "__main__":
    unittest.main()
