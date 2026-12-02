# SPDX-License-Identifier: GPL-2.0-or-later
"""Regression tests for FSA xnulinux evidence reconciliation."""
from __future__ import annotations

import importlib.util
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


def valid_manifest() -> dict:
    return {
        "operation_id": "xnulinux-ci-test-0001",
        "repositories": {
            "xnulinux": {"commit": XNU_SHA, "checks": [{"name": "preflight", "conclusion": "success"}]},
            "bdfs": {
                "commit": "2" * 40,
                "checks": [{"name": "schema", "conclusion": "success"}],
                "profile": {
                    "schema_version": "1.0.0",
                    "source_revision": XNU_SHA,
                    "qualification_state": "buildable",
                    "profile_digest": PROFILE_DIGEST,
                    "kernel_release": "test-kernel",
                },
            },
            "kport": {
                "commit": "3" * 40,
                "checks": [{"name": "profile-gate", "conclusion": "success"}],
                "artifact": {
                    "source_revision": XNU_SHA,
                    "profile_digest": PROFILE_DIGEST,
                    "kernel_release": "test-kernel",
                    "artifact_digest": ARTIFACT_DIGEST,
                },
            },
        },
    }


class ReconcileEvidenceTests(unittest.TestCase):
    def test_consistent_evidence_passes(self) -> None:
        self.assertEqual(MODULE.reconcile(valid_manifest()), [])

    def test_stale_profile_source_is_rejected(self) -> None:
        manifest = valid_manifest()
        manifest["repositories"]["bdfs"]["profile"]["source_revision"] = "4" * 40
        self.assertTrue(any("source_revision" in error for error in MODULE.reconcile(manifest)))

    def test_candidate_profile_is_rejected(self) -> None:
        manifest = valid_manifest()
        manifest["repositories"]["bdfs"]["profile"]["qualification_state"] = "candidate"
        self.assertTrue(any("not build-qualified" in error for error in MODULE.reconcile(manifest)))

    def test_failed_check_blocks_reconciliation(self) -> None:
        manifest = valid_manifest()
        manifest["repositories"]["kport"]["checks"][0]["conclusion"] = "failure"
        self.assertTrue(any("every required check" in error for error in MODULE.reconcile(manifest)))

    def test_artifact_profile_digest_mismatch_is_rejected(self) -> None:
        manifest = valid_manifest()
        manifest["repositories"]["kport"]["artifact"]["profile_digest"] = "c" * 64
        self.assertTrue(any("not built against" in error for error in MODULE.reconcile(manifest)))


if __name__ == "__main__":
    unittest.main()
