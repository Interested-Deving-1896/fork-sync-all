# SPDX-License-Identifier: GPL-2.0-or-later
"""Regression tests for the general FSA end-to-end readiness evaluator."""
from __future__ import annotations

import importlib.util
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/agnostic-end-to-end-readiness.py"
SPEC = importlib.util.spec_from_file_location("fsa_end_to_end_readiness", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

AS_OF = datetime(2026, 12, 13, 18, 0, tzinfo=timezone.utc)
REVISION = "a" * 40
SCOPE = "Interested-Deving-1896/fork-sync-all@revision-a"


def valid_document() -> dict:
    stages = []
    evidence = []
    for index, stage_id in enumerate(MODULE.STAGES):
        evidence_id = f"evidence-{stage_id}"
        revision_required = stage_id in {
            "implementation", "registration", "binding", "execution", "postconditions"
        }
        stages.append({
            "stage_id": stage_id,
            "required": True,
            "revision_required": revision_required,
            "owner": f"{stage_id}-owner",
            "authority": f"{stage_id}-authority",
            "dependency": None,
            "resolution_criterion": f"Verify {stage_id} with current evidence.",
            "evidence_refs": [evidence_id],
        })
        evidence.append({
            "evidence_id": evidence_id,
            "status": "verified",
            "observed_at": "2026-12-13T17:00:00Z",
            "source_ref": f"https://example.invalid/evidence/{stage_id}",
            "scope": SCOPE,
            **({"revision": REVISION} if revision_required else {}),
            "verifier": "offline-fixture-verifier/v1",
        })
    return {
        "schema_version": MODULE.SCHEMA_VERSION,
        "outcome": {
            "outcome_id": "fsa-engine-acceptance",
            "title": "FSA engine is operational end-to-end",
            "scope": SCOPE,
            "revision": REVISION,
        },
        "stages": stages,
        "evidence": evidence,
    }


class EndToEndReadinessTests(unittest.TestCase):
    def assess(self, document: dict) -> dict:
        return MODULE.assess(document, AS_OF)["assessment"]

    def stage(self, document: dict, stage_id: str) -> dict:
        return next(item for item in document["stages"] if item["stage_id"] == stage_id)

    def evidence(self, document: dict, evidence_id: str) -> dict:
        return next(item for item in document["evidence"] if item["evidence_id"] == evidence_id)

    def test_fully_verified_exact_scope_and_revision_is_evidence_complete_but_untrusted(self) -> None:
        result = self.assess(valid_document())
        self.assertTrue(result["evidence_complete"])
        self.assertFalse(result["end_to_end_ready"])
        self.assertEqual(result["outcome_status"], "evidence-complete-untrusted")
        self.assertEqual(result["resolved_required_stage_count"], 8)
        self.assertEqual(result["blocking_finding_count"], 0)
        self.assertEqual(result["unknown_finding_count"], 0)

    def test_versioned_report_schema_pins_lifecycle_and_claim_boundary(self) -> None:
        schema_path = ROOT / "schema/end-to-end-readiness-report.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        properties = schema["properties"]
        self.assertEqual(properties["engine"]["properties"]["lifecycle"]["const"], "pending")
        self.assertEqual(properties["assessment"]["properties"]["end_to_end_ready"]["const"], False)
        finding_schema = properties["assessment"]["properties"]["findings"]["items"]["properties"]
        self.assertIn("accepted-limitation", finding_schema["classification"]["enum"])
        self.assertIn("evidence_freshness", finding_schema)

    def test_assessment_output_matches_report_envelope(self) -> None:
        report = MODULE.assess(valid_document(), AS_OF)
        self.assertEqual(report["schema_version"], "1.0.0")
        self.assertEqual(report["engine"]["execution_mode"], "offline-read-only")
        self.assertEqual(report["assessment"]["outcome_status"], "evidence-complete-untrusted")
        self.assertFalse(report["assessment"]["end_to_end_ready"])

    def test_findings_retain_evidence_revision_and_freshness_metadata(self) -> None:
        report = MODULE.assess(valid_document(), AS_OF)
        finding = next(
            item for item in report["assessment"]["findings"]
            if item["stage_id"] == "implementation"
        )
        freshness = finding["evidence_freshness"][0]
        self.assertEqual(freshness["evidence_id"], "evidence-implementation")
        self.assertEqual(freshness["revision"], REVISION)
        self.assertEqual(freshness["observed_at"], "2026-12-13T17:00:00Z")
        self.assertEqual(freshness["scope"], SCOPE)

    def test_engine_lifecycle_stays_pending_without_canonical_authorities(self) -> None:
        report = MODULE.assess(valid_document(), AS_OF)
        self.assertEqual(report["engine"]["lifecycle"], "pending")
        self.assertEqual(report["engine"]["registration_authority"], "#1168")
        self.assertEqual(report["engine"]["binding_authority"], "#1175")

    def test_missing_implementation_is_a_blocker(self) -> None:
        document = valid_document()
        self.stage(document, "implementation")["evidence_refs"] = []
        result = self.assess(document)
        finding = next(x for x in result["findings"] if x["stage_id"] == "implementation")
        self.assertEqual(finding["classification"], "blocking")
        self.assertEqual(finding["code"], "REQUIRED_EVIDENCE_MISSING")
        self.assertFalse(result["end_to_end_ready"])

    def test_unregistered_engine_is_not_treated_as_implemented(self) -> None:
        document = valid_document()
        self.stage(document, "registration")["evidence_refs"] = []
        result = self.assess(document)
        finding = next(x for x in result["findings"] if x["stage_id"] == "registration")
        self.assertEqual(finding["classification"], "blocking")

    def test_missing_workflow_binding_is_a_blocker(self) -> None:
        document = valid_document()
        self.stage(document, "binding")["evidence_refs"] = []
        self.assertFalse(self.assess(document)["end_to_end_ready"])

    def test_workflow_present_but_never_invoked_is_not_completion(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-execution")["status"] = "pending"
        result = self.assess(document)
        finding = next(x for x in result["findings"] if x["stage_id"] == "execution")
        self.assertEqual(finding["code"], "EVIDENCE_PENDING")
        self.assertFalse(result["end_to_end_ready"])

    def test_failed_check_blocks(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-implementation")["status"] = "failed"
        self.assertEqual(
            next(x for x in self.assess(document)["findings"] if x["stage_id"] == "implementation")["classification"],
            "blocking",
        )

    def test_skipped_check_is_not_a_pass(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-execution")["status"] = "skipped"
        finding = next(x for x in self.assess(document)["findings"] if x["stage_id"] == "execution")
        self.assertEqual(finding["code"], "CHECK_SKIPPED")

    def test_stale_evidence_blocks(self) -> None:
        document = valid_document()
        self.stage(document, "implementation")["max_age_seconds"] = 60
        finding = next(x for x in self.assess(document)["findings"] if x["stage_id"] == "implementation")
        self.assertEqual(finding["code"], "EVIDENCE_STALE")

    def test_mismatched_revision_blocks(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-postconditions")["revision"] = "b" * 40
        finding = next(x for x in self.assess(document)["findings"] if x["stage_id"] == "postconditions")
        self.assertEqual(finding["code"], "EVIDENCE_REVISION_MISMATCH")

    def test_missing_credentials_are_unknown_without_secret_values(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-prerequisites")["status"] = "unavailable"
        self.evidence(document, "evidence-prerequisites")["kind"] = "credential_access"
        result = self.assess(document)
        finding = next(x for x in result["findings"] if x["stage_id"] == "prerequisites")
        self.assertEqual(finding["classification"], "unknown")
        self.assertNotIn("token", str(result).lower())

    def test_authorization_denial_is_blocking_and_not_overridden(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-authorization")["status"] = "denied"
        finding = next(x for x in self.assess(document)["findings"] if x["stage_id"] == "authorization")
        self.assertEqual(finding["classification"], "blocking")
        self.assertEqual(finding["code"], "EVIDENCE_DENIED")

    def test_provider_capability_gap_is_unknown(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-prerequisites")["status"] = "unavailable"
        self.evidence(document, "evidence-prerequisites")["kind"] = "provider_capability"
        finding = next(x for x in self.assess(document)["findings"] if x["stage_id"] == "prerequisites")
        self.assertEqual(finding["classification"], "unknown")

    def test_quota_capacity_gap_is_unknown(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-prerequisites")["status"] = "unavailable"
        self.evidence(document, "evidence-prerequisites")["kind"] = "quota_capacity"
        finding = next(x for x in self.assess(document)["findings"] if x["stage_id"] == "prerequisites")
        self.assertEqual(finding["classification"], "unknown")

    def test_missing_postconditions_prevent_readiness(self) -> None:
        document = valid_document()
        self.stage(document, "postconditions")["evidence_refs"] = []
        self.assertFalse(self.assess(document)["end_to_end_ready"])

    def test_human_approval_pending_blocks(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-authorization")["status"] = "pending"
        self.evidence(document, "evidence-authorization")["kind"] = "human_approval"
        finding = next(x for x in self.assess(document)["findings"] if x["stage_id"] == "authorization")
        self.assertEqual(finding["code"], "EVIDENCE_PENDING")

    def test_contradictory_evidence_is_unknown(self) -> None:
        document = valid_document()
        extra = dict(self.evidence(document, "evidence-execution"))
        extra["evidence_id"] = "evidence-execution-conflict"
        extra["status"] = "failed"
        document["evidence"].append(extra)
        self.stage(document, "execution")["evidence_refs"].append(extra["evidence_id"])
        finding = next(x for x in self.assess(document)["findings"] if x["stage_id"] == "execution")
        self.assertEqual(finding["code"], "CONTRADICTORY_EVIDENCE")
        self.assertEqual(finding["classification"], "unknown")

    def test_optional_accepted_limitation_is_recorded_not_hidden(self) -> None:
        document = valid_document()
        stage = self.stage(document, "prerequisites")
        stage["required"] = False
        stage["evidence_refs"] = []
        stage["accepted_limitation"] = {
            "accepted_by": "#1319",
            "rationale": "This optional provider is outside the declared outcome scope.",
            "acceptance_evidence_ref": "acceptance-prerequisites",
        }
        document["evidence"].append({
            "evidence_id": "acceptance-prerequisites",
            "status": "verified",
            "observed_at": "2026-12-13T17:00:00Z",
            "source_ref": "https://example.invalid/acceptance/prerequisites",
            "scope": SCOPE,
            "verifier": "acceptance-evidence-verifier/v1",
        })
        result = self.assess(document)
        finding = next(x for x in result["findings"] if x["stage_id"] == "prerequisites")
        self.assertEqual(finding["classification"], "accepted-limitation")
        self.assertTrue(result["evidence_complete"])
        self.assertFalse(result["end_to_end_ready"])

    def test_missing_evidence_reference_is_unknown(self) -> None:
        document = valid_document()
        self.stage(document, "binding")["evidence_refs"] = ["not-present"]
        finding = next(x for x in self.assess(document)["findings"] if x["stage_id"] == "binding")
        self.assertEqual(finding["code"], "EVIDENCE_REFERENCE_MISSING")

    def test_scope_mismatch_blocks(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-specification")["scope"] = "another-scope"
        finding = next(x for x in self.assess(document)["findings"] if x["stage_id"] == "specification")
        self.assertEqual(finding["code"], "EVIDENCE_SCOPE_MISMATCH")

    def test_secret_bearing_input_fields_are_rejected(self) -> None:
        document = valid_document()
        document["evidence"][0]["api_token"] = "never-store-this"
        with self.assertRaisesRegex(ValueError, "secret-bearing field"):
            self.assess(document)

    def test_credential_bearing_source_reference_is_rejected_as_unknown(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-specification")["source_ref"] = "https://example.invalid/report?access_token=do-not-copy"
        finding = next(x for x in self.assess(document)["findings"] if x["stage_id"] == "specification")
        self.assertEqual(finding["code"], "EVIDENCE_SOURCE_REFERENCE_UNSAFE")
        self.assertNotIn("do-not-copy", str(finding))

    def test_naive_timestamp_is_rejected(self) -> None:
        document = valid_document()
        self.evidence(document, "evidence-specification")["observed_at"] = "2026-12-13T17:00:00"
        with self.assertRaisesRegex(ValueError, "include a timezone"):
            self.assess(document)


if __name__ == "__main__":
    unittest.main()
