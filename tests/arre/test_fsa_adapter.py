import unittest

from integrations.arre.fsa_adapter import RecallAdapterError, recall_project_context

SCOPE = "repo:example/project"
NOW = "2026-12-11T12:00:00Z"


def record(**overrides):
    value = {
        "id": "decision-1",
        "scope": SCOPE,
        "kind": "decision",
        "content": "Keep the provider-neutral API.",
        "classification": "internal",
        "provenance": {
            "source": "https://example.invalid/decision/1",
            "observed_at": "2026-12-11T11:00:00Z",
            "commit": "abc123",
            "evidence": ["https://example.invalid/decision/1"],
        },
    }
    value.update(overrides)
    return value


def recall(rows, **overrides):
    args = {"authorized_scope": SCOPE, "now": NOW}
    args.update(overrides)
    return recall_project_context(rows, **args)


class FSARecallTests(unittest.TestCase):
    def test_exact_scope_and_provenance_are_preserved(self):
        result = recall([record()])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["record"]["provenance"]["commit"], "abc123")
        self.assertFalse(result[0]["verified_execution"])

    def test_foreign_scope_is_not_recalled(self):
        self.assertEqual(recall([record(scope="repo:other")]), [])

    def test_proposal_is_not_promoted_to_verified_execution(self):
        proposal = record(kind="proposal")
        evidence = {"proposal-1": {"verifier": "fixture-verifier", "evidence_ref": "fixture://proof/1", "verified_at": NOW}}
        proposal["id"] = "proposal-1"
        self.assertFalse(recall([proposal], verification_evidence=evidence)[0]["verified_execution"])

    def test_outcome_requires_separate_verification_fixture(self):
        outcome = record(id="outcome-1", kind="outcome")
        self.assertFalse(recall([outcome])[0]["verified_execution"])
        evidence = {"outcome-1": {"verifier": "fixture-verifier", "evidence_ref": "fixture://proof/1", "verified_at": NOW}}
        result = recall([outcome], verification_evidence=evidence)[0]
        self.assertTrue(result["verified_execution"])
        self.assertEqual(result["verification"]["evidence_ref"], "fixture://proof/1")

    def test_stale_outcome_is_not_promoted_to_verified(self):
        outcome = record(id="outcome-1", kind="outcome", provenance={"source": "fixture", "observed_at": "2026-10-01T00:00:00Z"})
        evidence = {"outcome-1": {"verifier": "fixture-verifier", "evidence_ref": "fixture://proof/1", "verified_at": NOW}}
        result = recall([outcome], max_age_seconds=86400, verification_evidence=evidence)[0]
        self.assertTrue(result["stale"])
        self.assertFalse(result["verified_execution"])

    def test_verification_cannot_be_in_the_future(self):
        outcome = record(id="outcome-1", kind="outcome")
        evidence = {"outcome-1": {"verifier": "fixture-verifier", "evidence_ref": "fixture://proof/1", "verified_at": "2026-12-12T00:00:00Z"}}
        with self.assertRaisesRegex(RecallAdapterError, "future"):
            recall([outcome], verification_evidence=evidence)

    def test_verification_cannot_predate_observation(self):
        outcome = record(id="outcome-1", kind="outcome")
        evidence = {"outcome-1": {"verifier": "fixture-verifier", "evidence_ref": "fixture://proof/1", "verified_at": "2026-12-11T10:00:00Z"}}
        with self.assertRaisesRegex(RecallAdapterError, "predate"):
            recall([outcome], verification_evidence=evidence)

    def test_stale_evidence_is_marked_not_silently_current(self):
        stale = record(provenance={"source": "fixture", "observed_at": "2026-10-01T00:00:00Z"})
        self.assertTrue(recall([stale], max_age_seconds=86400)[0]["stale"])

    def test_missing_provenance_timestamp_fails_closed(self):
        with self.assertRaisesRegex(RecallAdapterError, "observed_at"):
            recall([record(provenance={"source": "fixture"})])

    def test_versioned_record_requires_typed_metadata(self):
        versioned = record(
            schema_version="arre.record.v1",
            revision=1,
            owner={"principal": "user:fixture"},
            scope_dimensions={"repository": "example/project"},
            retention={"policy": "explicit", "consent_recorded_at": NOW},
            lifecycle="active",
            references=[],
            quality={"completeness": "complete"},
        )
        self.assertEqual(len(recall([versioned])), 1)

    def test_non_active_versioned_record_is_not_recalled(self):
        versioned = record(
            schema_version="arre.record.v1",
            revision=1,
            owner={"principal": "user:fixture"},
            scope_dimensions={"repository": "example/project"},
            retention={"policy": "explicit", "consent_recorded_at": NOW},
            lifecycle="expired",
            references=[],
            quality={},
        )
        self.assertEqual(recall([versioned]), [])

    def test_conflicting_duplicate_ids_fail_closed(self):
        with self.assertRaisesRegex(RecallAdapterError, "conflicting"):
            recall([record(), record(content="different")])


if __name__ == "__main__":
    unittest.main()

