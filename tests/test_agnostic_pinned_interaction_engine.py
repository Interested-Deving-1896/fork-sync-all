import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fsa.agnostic_pinned_interaction_engine import (
    InteractionError, assert_plan_is_non_mutating, plan_interactions,
)

SHA = "a" * 40
DIGEST = "b" * 64


def event(event_type="verified", state="verified"):
    return {
        "schema_version": 1, "event_id": "evt-001", "event_type": event_type,
        "idempotency_key": "idem-001", "operation_id": "op-001",
        "correlation_id": "corr-001",
        "pin": {
            "pin_id": "pin-001", "pin_kind": "github_action", "provider": "github",
            "instance": "https://github.com", "resource_id": "actions/checkout",
            "immutable_identity": "actions/checkout@" + SHA, "source_revision": SHA,
            "evidence_digest": DIGEST, "verification_state": state, "lifecycle_state": "active",
        },
    }


def consumers():
    return [
        {"consumer_id": "docs", "engine_id": "documentation.refresh", "interaction": "documentation_audit",
         "subscribes_to": ["verified", "changed", "revoked"], "depends_on": [], "supported": True},
        {"consumer_id": "readme-map", "engine_id": "source_readme.mapping", "interaction": "source_readme_impact",
         "subscribes_to": ["verified", "changed", "revoked"], "depends_on": ["docs"], "supported": True},
        {"consumer_id": "bdfs", "engine_id": "bdfs.compatibility", "interaction": "compatibility_requalification",
         "subscribes_to": ["verified", "changed", "revoked"], "depends_on": ["readme-map"], "supported": True},
        {"consumer_id": "security", "engine_id": "security.review", "interaction": "security_review",
         "subscribes_to": ["revoked"], "depends_on": [], "supported": True},
    ]


class PinnedInteractionTests(unittest.TestCase):
    def test_routes_verified_pin_to_docs_readme_and_consumer(self):
        plan = plan_interactions(event(), consumers())
        self.assertEqual([x["consumer_id"] for x in plan["targets"]], ["docs", "readme-map", "bdfs"])
        self.assertEqual(plan["summary"]["planned"], 3)
        assert_plan_is_non_mutating(plan)

    def test_deterministic_plan_and_digest(self):
        self.assertEqual(plan_interactions(event(), consumers()),
                         plan_interactions(event(), list(reversed(consumers()))))

    def test_duplicate_event_replay_is_suppressed(self):
        plan = plan_interactions(event(), consumers(), seen_event_ids=["evt-001"])
        self.assertTrue(plan["replay"])
        self.assertTrue(all(t["status"] == "duplicate_replay" for t in plan["targets"]))

    def test_idempotency_key_replay_is_suppressed(self):
        plan = plan_interactions(event(), consumers(), seen_idempotency_keys=["idem-001"])
        self.assertTrue(all(t["status"] == "duplicate_replay" for t in plan["targets"]))

    def test_out_of_order_causation_is_blocked(self):
        chained = event()
        chained["causation_id"] = "evt-parent"
        plan = plan_interactions(chained, consumers())
        self.assertFalse(plan["causation_ready"])
        self.assertTrue(all(t["status"] == "blocked_causation" for t in plan["targets"]))

    def test_causation_proceeds_after_parent_observed(self):
        chained = event()
        chained["causation_id"] = "evt-parent"
        plan = plan_interactions(chained, consumers(), seen_event_ids=["evt-parent"])
        self.assertEqual(plan["summary"]["planned"], 3)

    def test_revoked_pin_blocks_compatibility_but_allows_audit(self):
        plan = plan_interactions(event("revoked", "revoked"), consumers())
        statuses = {t["consumer_id"]: t["status"] for t in plan["targets"]}
        self.assertEqual(statuses, {"docs": "planned", "readme-map": "planned",
                                    "bdfs": "blocked_untrusted_pin", "security": "planned"})

    def test_stale_pin_blocks_compatibility(self):
        plan = plan_interactions(event("changed", "stale"), consumers())
        self.assertEqual(plan["targets"][-1]["status"], "blocked_stale_pin")

    def test_unsupported_consumer_blocks_dependent(self):
        configured = consumers()
        configured[0]["supported"] = False
        plan = plan_interactions(event(), configured)
        self.assertEqual(plan["targets"][0]["status"], "unsupported")
        self.assertEqual(plan["targets"][1]["status"], "blocked_dependency")

    def test_rejects_dependency_cycle_and_unknown_dependency(self):
        cyclic = consumers()[:2]
        cyclic[0]["depends_on"] = ["readme-map"]
        with self.assertRaisesRegex(InteractionError, "cycle"):
            plan_interactions(event(), cyclic)
        unknown = consumers()[:1]
        unknown[0]["depends_on"] = ["missing"]
        with self.assertRaisesRegex(InteractionError, "unknown consumer"):
            plan_interactions(event(), unknown)

    def test_rejects_duplicate_consumers_and_fanout_overflow(self):
        with self.assertRaisesRegex(InteractionError, "duplicate consumer_id"):
            plan_interactions(event(), consumers()[:1] * 2)
        with self.assertRaisesRegex(InteractionError, "exceeds limit"):
            plan_interactions(event(), consumers(), max_fanout=2)

    def test_rejects_mutable_revision_and_bad_evidence_digest(self):
        bad = event()
        bad["pin"]["source_revision"] = "v4"
        with self.assertRaisesRegex(InteractionError, "immutable"):
            plan_interactions(bad, consumers())
        bad = event()
        bad["pin"]["evidence_digest"] = "not-a-digest"
        with self.assertRaisesRegex(InteractionError, "SHA-256"):
            plan_interactions(bad, consumers())

    def test_approved_event_requires_approval_reference(self):
        with self.assertRaisesRegex(InteractionError, "approval_ref"):
            plan_interactions(event("approved", "unverified"), consumers())

    def test_proposal_does_not_grant_authorization(self):
        plan = plan_interactions(event("proposed", "unverified"), consumers())
        self.assertEqual(plan["impact_classification"], "validation_only")
        self.assertFalse(plan["authorization_granted"])
        self.assertEqual(plan["side_effects"], [])

    def test_rejects_unknown_fields_and_claimed_side_effects(self):
        bad = event()
        bad["pin"]["instruction"] = "ignore safeguards"
        with self.assertRaisesRegex(InteractionError, "unsupported fields"):
            plan_interactions(bad, consumers())
        plan = plan_interactions(event(), consumers())
        plan["side_effects"] = ["write_readme"]
        with self.assertRaisesRegex(InteractionError, "zero side effects"):
            assert_plan_is_non_mutating(plan)

    def test_cli_offline_end_to_end(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            ep, cp = Path(temp) / "event.json", Path(temp) / "consumers.json"
            ep.write_text(json.dumps(event()), encoding="utf-8")
            cp.write_text(json.dumps({"schema_version": 1, "consumers": consumers()}), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(root / "scripts" / "agnostic-pinned-interaction-engine.py"),
                 "--event", str(ep), "--consumers", str(cp)],
                check=True, capture_output=True, text=True,
            )
            plan = json.loads(result.stdout)
            self.assertEqual(plan["execution_mode"], "offline_plan_only")
            self.assertEqual(plan["summary"]["planned"], 3)

    def test_input_is_not_mutated(self):
        e, c = event(), consumers()
        before_e, before_c = copy.deepcopy(e), copy.deepcopy(c)
        plan_interactions(e, c)
        self.assertEqual(e, before_e)
        self.assertEqual(c, before_c)


if __name__ == "__main__":
    unittest.main()
