import importlib.util
import pathlib
import unittest

MODULE = pathlib.Path(__file__).parents[1] / "engines" / "draft-readiness" / "planner.py"
SPEC = importlib.util.spec_from_file_location("draft_readiness_planner", MODULE)
PLANNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PLANNER)
evaluate = PLANNER.evaluate

POLICY = {"schema_version": 1, "enabled": False, "mode": "dry_run",
          "allow_provider_mutations": False}

def snapshot(**overrides):
    value = {
        "provider": "gitlab", "title": "feat: add capability", "draft": False,
        "source_head_sha": "abc123", "author_declared_ready": True,
        "pipeline": {"sha": "abc123", "status": "success"},
        "has_conflicts": False, "blocking_discussions_resolved": True,
        "acceptance_criteria": {"required": 3, "completed": 3},
        "required_reviews": {"required": 1, "completed": 1},
        "approvals": {"required": 1, "received": 1},
        "security_gate": "passed", "policy_gate": "passed", "merge_authorized": False,
    }
    value.update(overrides)
    return value

class DraftReadinessTests(unittest.TestCase):
    def test_complete_evidence_without_merge_authorization_is_review_ready(self):
        result = evaluate(snapshot(), POLICY)
        self.assertEqual(result["disposition"], "READY_FOR_REVIEW")
        self.assertFalse(result["merge_authorized"])
        self.assertEqual(result["provider_action"], "none")

    def test_draft_flag_and_title_prefix_keep_draft(self):
        for changes in ({"draft": True}, {"title": "WIP: work"}, {"title": "[Draft] work"}):
            self.assertEqual(evaluate(snapshot(**changes), POLICY)["disposition"], "KEEP_DRAFT")

    def test_missing_author_declaration_keeps_draft(self):
        self.assertEqual(evaluate(snapshot(author_declared_ready=False), POLICY)["disposition"], "KEEP_DRAFT")

    def test_pipeline_must_match_exact_head(self):
        result = evaluate(snapshot(pipeline={"sha": "old", "status": "success"}), POLICY)
        self.assertEqual(result["disposition"], "BLOCKED")
        self.assertIn("pipeline_not_for_current_head", result["blockers"])

    def test_failed_pipeline_blocks(self):
        result = evaluate(snapshot(pipeline={"sha": "abc123", "status": "failed"}), POLICY)
        self.assertEqual(result["disposition"], "BLOCKED")

    def test_conflicts_and_unresolved_discussions_block(self):
        result = evaluate(snapshot(has_conflicts=True, blocking_discussions_resolved=False), POLICY)
        self.assertEqual(result["disposition"], "BLOCKED")
        self.assertIn("merge_conflicts", result["blockers"])
        self.assertIn("blocking_discussions_unresolved", result["blockers"])

    def test_incomplete_acceptance_blocks(self):
        result = evaluate(snapshot(acceptance_criteria={"required": 3, "completed": 2}), POLICY)
        self.assertEqual(result["disposition"], "BLOCKED")

    def test_missing_evidence_fails_closed(self):
        result = evaluate(snapshot(security_gate=None), POLICY)
        self.assertEqual(result["disposition"], "NEEDS_HUMAN_DECISION")

    def test_merge_ready_is_still_non_executing(self):
        result = evaluate(snapshot(merge_authorized=True), POLICY)
        self.assertEqual(result["disposition"], "READY_TO_MERGE")
        self.assertFalse(result["merge_authorized"])
        self.assertFalse(result["executed"])

    def test_unsafe_policy_rejected(self):
        with self.assertRaises(ValueError):
            evaluate(snapshot(), {**POLICY, "allow_provider_mutations": True})

if __name__ == "__main__":
    unittest.main()
