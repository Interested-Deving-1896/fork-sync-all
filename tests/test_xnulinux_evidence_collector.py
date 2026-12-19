# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for authenticated GitHub evidence collection."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "fsa_xnulinux_collector", ROOT / "scripts/xnulinux/collect-github-evidence.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

XNU_SHA, BDFS_SHA, KPORT_SHA = "1" * 40, "2" * 40, "3" * 40
REPOSITORIES = {
    "xnulinux": "Interested-Deving-1896/xnulinux",
    "bdfs": "Interested-Deving-1896/btrfs-dwarfs-framework",
    "kport": "Interested-Deving-1896/KPort",
}
REQUIRED = {
    "xnulinux": ["host-profile", "build"],
    "bdfs": ["unit-tests", "profile-validation"],
    "kport": ["profile-gate", "source-bundle"],
}


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.profile = self.root / "profile.json"
        self.profile_document = {
            "schema_version": "1.0.0",
            "profile_id": "fixture-arm64",
            "host": {"kernel_release": "fixture-kernel"},
            "xnulinux": {"source_revision": XNU_SHA},
            "qualification": {"state": "buildable"},
        }
        self.profile_raw = json.dumps(self.profile_document, sort_keys=True)
        self.profile.write_text(self.profile_raw, encoding="utf-8")
        digest = hashlib.sha256(self.profile_raw.encode()).hexdigest()
        self.artifact = self.root / "bundle.tar.gz"
        provenance = {
            "artifact_type": "xnulinux-source-bundle",
            "source_revision": XNU_SHA,
            "profile_sha256": digest,
            "kernel_release": "fixture-kernel",
            "schema_version": "1.0.0",
        }
        payload = json.dumps(provenance).encode()
        with tarfile.open(self.artifact, "w:gz") as archive:
            info = tarfile.TarInfo("xnulinux-build-provenance.json")
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))

    def tearDown(self):
        self.temp.cleanup()

    def api(self, wrong_check_head=False, wrong_run_head=False, latest_check_failed=False):
        def fake(path, token):
            if "/actions/runs/" in path:
                return {
                    "head_sha": "9" * 40 if wrong_run_head else KPORT_SHA,
                    "path": ".github/workflows/xnulinux-profile-gated-bundle.yml",
                    "status": "completed",
                    "conclusion": "success",
                }
            for name, repository in REPOSITORIES.items():
                if f"/repos/{repository}/commits/" in path:
                    sha = {"xnulinux": XNU_SHA, "bdfs": BDFS_SHA, "kport": KPORT_SHA}[name]
                    checks = [{
                        "name": check_name,
                        "status": "completed",
                        "conclusion": "success",
                        "head_sha": ("9" * 40 if wrong_check_head else sha),
                        "created_at": "2026-12-01T00:00:00Z",
                    } for check_name in REQUIRED[name]]
                    if latest_check_failed:
                        checks.append({
                            "name": REQUIRED[name][0],
                            "status": "completed",
                            "conclusion": "failure",
                            "head_sha": sha,
                            "created_at": "2026-12-02T00:00:00Z",
                        })
                    return {"check_runs": checks}
            raise AssertionError(f"unexpected API path: {path}")
        return fake

    def collect(self, api=None):
        return MODULE.collect_manifest(
            operation_id="fixture-operation",
            repositories=REPOSITORIES,
            required_checks=REQUIRED,
            xnulinux_commit=XNU_SHA,
            bdfs_commit=BDFS_SHA,
            kport_commit=KPORT_SHA,
            kport_run_id=42,
            profile_path=self.profile,
            artifact_path=self.artifact,
            token="test-token",
            api_get=api or self.api(),
        )

    def test_collects_exact_head_checks_profile_and_artifact(self):
        manifest = self.collect()
        repos = manifest["repositories"]
        self.assertEqual(repos["xnulinux"]["checks"][0]["head_sha"], XNU_SHA)
        self.assertEqual(repos["bdfs"]["profile"]["profile_json"], self.profile_raw)
        self.assertEqual(repos["kport"]["artifact"]["source_revision"], XNU_SHA)
        self.assertEqual(repos["kport"]["artifact"]["kernel_release"], "fixture-kernel")

    def test_accepts_both_native_git_object_id_lengths(self):
        self.assertTrue(MODULE.GIT_OBJECT_ID.fullmatch("a" * 40))
        self.assertTrue(MODULE.GIT_OBJECT_ID.fullmatch("b" * 64))
        self.assertFalse(MODULE.GIT_OBJECT_ID.fullmatch("c" * 41))

    def test_rejects_check_from_another_commit(self):
        with self.assertRaisesRegex(MODULE.EvidenceError, "another SHA"):
            self.collect(self.api(wrong_check_head=True))

    def test_rejects_newer_failed_check_attempt(self):
        with self.assertRaisesRegex(MODULE.EvidenceError, "failed"):
            self.collect(self.api(latest_check_failed=True))

    def test_rejects_kport_run_from_another_commit(self):
        with self.assertRaisesRegex(MODULE.EvidenceError, "run head_sha"):
            self.collect(self.api(wrong_run_head=True))

    def test_rejects_candidate_profile(self):
        self.profile_document["qualification"]["state"] = "candidate"
        self.profile.write_text(json.dumps(self.profile_document), encoding="utf-8")
        with self.assertRaisesRegex(MODULE.EvidenceError, "not independently build-qualified"):
            self.collect()


if __name__ == "__main__":
    unittest.main()
