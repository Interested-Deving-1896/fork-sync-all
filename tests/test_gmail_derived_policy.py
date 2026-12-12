import unittest
from datetime import datetime, time, timedelta, timezone

from scripts.gmail_derived_policy import (
    EntitlementState, IntegrationState, ProviderEntitlement, QuietWindow,
    ReviewerEvidence, SchedulingAction, WorkClass, entitlement_usable,
    reviewer_readiness, schedule_work, work_class_for_priority_tier,
)


class SchedulingTests(unittest.TestCase):
    def setUp(self):
        self.window = QuietWindow("America/Los_Angeles", time(19), time(23))

    def test_canonical_priority_tiers_require_explicit_deferral_opt_in(self):
        self.assertEqual(work_class_for_priority_tier(1), WorkClass.CRITICAL)
        self.assertEqual(work_class_for_priority_tier(2), WorkClass.HIGH)
        self.assertEqual(work_class_for_priority_tier(3), WorkClass.NORMAL)
        self.assertEqual(work_class_for_priority_tier(4), WorkClass.NORMAL)
        self.assertEqual(work_class_for_priority_tier(4, explicitly_deferrable=True), WorkClass.DEFERRABLE)
        with self.assertRaises(ValueError):
            work_class_for_priority_tier(5)

    def test_critical_work_is_never_deferred(self):
        now = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
        result = schedule_work(WorkClass.CRITICAL, now, self.window)
        self.assertEqual(result.action, SchedulingAction.RUN_NOW)
        self.assertEqual(result.run_at, now)

    def test_deferrable_work_moves_to_next_local_quiet_window(self):
        now = datetime(2026, 12, 1, 18, tzinfo=timezone.utc)
        result = schedule_work(WorkClass.DEFERRABLE, now, self.window)
        self.assertEqual(result.action, SchedulingAction.DEFER)
        self.assertEqual(result.run_at.hour, 19)
        self.assertEqual(result.run_at.tzinfo.key, "America/Los_Angeles")

    def test_normal_work_is_not_silently_deferred(self):
        now = datetime(2026, 12, 1, 18, tzinfo=timezone.utc)
        result = schedule_work(WorkClass.NORMAL, now, self.window)
        self.assertEqual(result.action, SchedulingAction.RUN_NOW)

    def test_deadline_prevents_late_defer(self):
        now = datetime(2026, 12, 1, 18, tzinfo=timezone.utc)
        deadline = datetime(2026, 12, 1, 20, tzinfo=timezone.utc)
        result = schedule_work(WorkClass.DEFERRABLE, now, self.window, deadline=deadline)
        self.assertEqual(result.action, SchedulingAction.REJECT)

    def test_capacity_unavailable_inside_window_returns_bounded_retry(self):
        now = datetime(2026, 12, 2, 4, tzinfo=timezone.utc)
        result = schedule_work(WorkClass.DEFERRABLE, now, self.window, capacity_available=False)
        self.assertEqual(result.action, SchedulingAction.DEFER)
        self.assertEqual(result.run_at, now + timedelta(minutes=5))

    def test_overnight_window_uses_previous_weekday_after_midnight(self):
        monday_only = QuietWindow("UTC", time(22), time(2), frozenset({0}))
        tuesday_0100 = datetime(2026, 12, 1, 1, tzinfo=timezone.utc)
        result = schedule_work(WorkClass.DEFERRABLE, tuesday_0100, monday_only)
        self.assertEqual(result.action, SchedulingAction.RUN_NOW)

    def test_overnight_window_does_not_extend_into_ineligible_previous_day(self):
        monday_only = QuietWindow("UTC", time(22), time(2), frozenset({0}))
        wednesday_0100 = datetime(2026, 12, 2, 1, tzinfo=timezone.utc)
        result = schedule_work(WorkClass.DEFERRABLE, wednesday_0100, monday_only, max_deferral=timedelta(days=7))
        self.assertEqual(result.action, SchedulingAction.DEFER)
        self.assertEqual(result.run_at.weekday(), 0)

    def test_equal_window_boundaries_are_rejected(self):
        with self.assertRaises(ValueError):
            QuietWindow("UTC", time(19), time(19))

    def test_naive_datetime_is_rejected(self):
        with self.assertRaises(ValueError):
            schedule_work(WorkClass.DEFERRABLE, datetime(2026, 12, 1), self.window)


class EntitlementTests(unittest.TestCase):
    def record(self, **overrides):
        values = dict(provider="google", product="Gemini Enterprise", model="model-x",
                      harness="Antigravity", agent="agent-a", runner="runner-a",
                      owner="individual", state=EntitlementState.AVAILABLE,
                      integration=IntegrationState.SUPPORTED,
                      secret_reference="secrets/GEMINI_API_KEY",
                      evidence_at=datetime(2026, 12, 1, tzinfo=timezone.utc))
        values.update(overrides)
        return ProviderEntitlement(**values)

    def test_explicit_fresh_entitlement_is_usable(self):
        ok, _ = entitlement_usable(self.record(), datetime(2026, 12, 1, 1, tzinfo=timezone.utc))
        self.assertTrue(ok)

    def test_no_license_is_not_entitled(self):
        ok, reason = entitlement_usable(self.record(state=EntitlementState.NOT_ENTITLED), datetime(2026, 12, 1, 1, tzinfo=timezone.utc))
        self.assertFalse(ok)
        self.assertIn("not_entitled", reason)

    def test_documented_only_integration_is_not_usable(self):
        ok, _ = entitlement_usable(self.record(integration=IntegrationState.DOCUMENTED_ONLY), datetime(2026, 12, 1, 1, tzinfo=timezone.utc))
        self.assertFalse(ok)

    def test_stale_evidence_is_not_usable(self):
        ok, _ = entitlement_usable(self.record(evidence_at=datetime(2026, 10, 1, tzinfo=timezone.utc)), datetime(2026, 12, 1, tzinfo=timezone.utc))
        self.assertFalse(ok)

    def test_secret_value_is_rejected(self):
        ok, _ = entitlement_usable(self.record(secret_reference="Bearer abc123"), datetime(2026, 12, 1, 1, tzinfo=timezone.utc))
        self.assertFalse(ok)

    def test_negative_evidence_age_policy_is_rejected(self):
        ok, reason = entitlement_usable(
            self.record(max_evidence_age=timedelta(days=-1)),
            datetime(2026, 12, 1, 1, tzinfo=timezone.utc))
        self.assertFalse(ok)
        self.assertIn("cannot be negative", reason)


class ReviewerReadinessTests(unittest.TestCase):
    def test_missing_review_evidence_blocks_readiness(self):
        result = reviewer_readiness(ReviewerEvidence(scope="small change"))
        self.assertFalse(result.ready)
        self.assertIn("human_reviewer", result.missing)
        self.assertIn("test_evidence", result.missing)

    def test_complete_review_evidence_is_ready(self):
        result = reviewer_readiness(ReviewerEvidence(
            scope="one module", rationale="fix scheduling decision",
            source_revision="abc123", test_evidence="12 offline tests pass",
            compatibility="Python 3.10+", known_risks="none known",
            unresolved_blockers="none", human_reviewer="CODEOWNER required"))
        self.assertTrue(result.ready)
        self.assertEqual(result.missing, ())


if __name__ == "__main__":
    unittest.main()
