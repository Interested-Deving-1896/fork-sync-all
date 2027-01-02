# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for authenticated GitHub evidence collection and Claim Calibration inputs."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import tarfile
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "fsa_xnulinux_collector", ROOT / "scripts/xnulinux/collect-github-evidence.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
CALIBRATION_SPEC = importlib.util.spec_from_file_location(
    "fsa_claim_calibration", ROOT / "scripts/claim_calibration.py"
)
assert CALIBRATION_SPEC and CALIBRATION_SPEC.loader
CALIBRATION = importlib.util.module_from_spec(CALIBRATION_SPEC)
CALIBRATION_SPEC.loader.exec_module(CALIBRATION)

XNU_SHA, BDFS_SHA, KPORT_SHA = "1" * 40, "2" * 40, "3" * 40
MISSING = object()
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
        self.now = datetime.now(timezone.utc)
        self.observed_at = self.now.isoformat().replace("+00:00", "Z")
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

    def api(self, wrong_check_head=False, wrong_run_head=False, latest_check_failed=False,
            check_completed_at=MISSING, run_completed_at=MISSING, missing_app=False):
        check_time = self.observed_at if check_completed_at is MISSING else check_completed_at
        run_time = self.observed_at if run_completed_at is MISSING else run_completed_at

        def fake(path, token):
            if "/actions/runs/" in path:
                return {
                    "id": 42,
                    "head_sha": "9" * 40 if wrong_run_head else KPORT_SHA,
                    "path": ".github/workflows/xnulinux-profile-gated-bundle.yml",
                    "status": "completed",
                    "conclusion": "success",
                    "completed_at": run_time,
                }
            for name, repository in REPOSITORIES.items():
                if f"/repos/{repository}/commits/" in path:
                    sha = {"xnulinux": XNU_SHA, "bdfs": BDFS_SHA, "kport": KPORT_SHA}[name]
                    checks = [{
                        "id": index + 1,
                        "name": check_name,
                        "status": "completed",
                        "conclusion": "success",
                        "head_sha": ("9" * 40 if wrong_check_head else sha),
                        "created_at": check_time or self.observed_at,
                        "completed_at": check_time,
                        "app": {} if missing_app else {"slug": "fixture-checker"},
                    } for index, check_name in enumerate(REQUIRED[name])]
                    if latest_check_failed:
                        checks.append({
                            "id": 99,
                            "name": REQUIRED[name][0],
                            "status": "completed",
                            "conclusion": "failure",
                            "head_sha": sha,
                            "created_at": (self.now + timedelta(seconds=1)).isoformat().replace("+00:00", "Z"),
                            "completed_at": self.observed_at,
                            "app": {"slug": "fixture-checker"},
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
            now=self.now,
        )

    def test_collects_exact_head_checks_profile_artifact_and_claim_inputs(self):
        manifest = self.collect()
        repos = manifest["repositories"]
        self.assertEqual(repos["xnulinux"]["checks"][0]["head_sha"], XNU_SHA)
        self.assertEqual(repos["xnulinux"]["checks"][0]["id"], 1)
        self.assertEqual(repos["bdfs"]["profile"]["profile_json"], self.profile_raw)
        self.assertEqual(repos["kport"]["artifact"]["source_revision"], XNU_SHA)
        self.assertEqual(repos["kport"]["artifact"]["kernel_release"], "fixture-kernel")
        self.assertEqual(len(manifest["claims"]), sum(map(len, REQUIRED.values())) + 1)
        self.assertEqual(len(manifest["evidence"]), len(manifest["claims"]))
        check_claim = manifest["claims"][0]
        check_evidence = manifest["evidence"][0]
        self.assertEqual(check_claim["scope"], check_evidence["scope"])
        self.assertEqual(check_claim["asserted_state"], "completed")
        self.assertEqual(check_evidence["source_revision"], XNU_SHA)
        self.assertEqual(check_evidence["verifier"], "github-check-runs-api/fixture-checker")
        self.assertTrue(check_evidence["fresh"])
        artifact_claim = manifest["claims"][-1]
        artifact_evidence = manifest["evidence"][-1]
        self.assertEqual(artifact_claim["kind"], "verified")
        self.assertEqual(artifact_evidence["artifact_source_revision"], XNU_SHA)
        self.assertEqual(artifact_evidence["profile_digest"], repos["bdfs"]["profile"]["profile_digest"])

    def test_claim_calibration_consumes_collector_output(self):
        manifest = self.collect()
        result = CALIBRATION.evaluate({"claims": manifest["claims"], "evidence": manifest["evidence"]})
        self.assertEqual(result["summary"]["supported"], len(manifest["claims"]))
        self.assertEqual(result["summary"]["inconclusive"], 0)

    def test_stale_source_timestamps_are_not_marked_fresh(self):
        stale = (self.now - timedelta(hours=25)).isoformat().replace("+00:00", "Z")
        manifest = self.collect(self.api(check_completed_at=stale, run_completed_at=stale))
        self.assertTrue(all(item["fresh"] is False for item in manifest["evidence"]))
        result = CALIBRATION.evaluate({"claims": manifest["claims"], "evidence": manifest["evidence"]})
        self.assertEqual(result["summary"]["inconclusive"], len(manifest["claims"]))

    def test_future_source_timestamps_are_not_marked_fresh(self):
        future = (self.now + timedelta(minutes=1)).isoformat().replace("+00:00", "Z")
        manifest = self.collect(self.api(check_completed_at=future, run_completed_at=future))
        self.assertTrue(all(item["fresh"] is False for item in manifest["evidence"]))

    def test_rejects_missing_completion_timestamp(self):
        with self.assertRaisesRegex(MODULE.EvidenceError, "completion timestamp is missing"):
            self.collect(self.api(check_completed_at=None))

    def test_rejects_missing_artifact_run_completion_timestamp(self):
        with self.assertRaisesRegex(MODULE.EvidenceError, "completion timestamp is missing"):
            self.collect(self.api(run_completed_at=None))

    def test_rejects_missing_verifier_identity(self):
        with self.assertRaisesRegex(MODULE.EvidenceError, "no verifier app identity"):
            self.collect(self.api(missing_app=True))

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
