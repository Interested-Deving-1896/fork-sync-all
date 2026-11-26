"""Offline regression tests for Connectivity & Availability Engine."""
import unittest
from datetime import datetime, timezone

from scripts.connectivity_engine import build_snapshot, create_proposal, reconcile_proposal

NOW = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)


class ConnectivityEngineTests(unittest.TestCase):
    def observation(self, **changes):
        value = {
            "schema_version": 1, "observed_at": "2026-11-26T11:59:00Z",
            "source": "fixture", "provider": "github",
            "local_network": "online", "provider_api": "online", "authentication": "valid",
        }
        value.update(changes)
        return value

    def test_online_requires_all_positive_signals(self):
        snapshot = build_snapshot(self.observation(), NOW)
        self.assertEqual(snapshot["state"], "online")
        self.assertTrue(snapshot["capabilities"]["read_live"])
        self.assertFalse(snapshot["capabilities"]["execute_mutation"])

    def test_offline_disables_live_read_and_mutation(self):
        snapshot = build_snapshot(self.observation(local_network="offline"), NOW)
        self.assertEqual(snapshot["state"], "offline")
        self.assertFalse(snapshot["capabilities"]["read_live"])
        self.assertFalse(snapshot["capabilities"]["execute_mutation"])

    def test_provider_outage_and_auth_expiry_are_distinct(self):
        self.assertEqual(build_snapshot(self.observation(provider_api="offline"), NOW)["state"], "provider_unavailable")
        self.assertEqual(build_snapshot(self.observation(authentication="expired"), NOW)["state"], "auth_required")

    def test_rate_limit_and_degradation_are_not_healthy(self):
        self.assertEqual(build_snapshot(self.observation(rate_limited=True), NOW)["state"], "degraded")
        self.assertEqual(build_snapshot(self.observation(service_degraded=True), NOW)["state"], "degraded")

    def test_unknown_signal_fails_closed(self):
        snapshot = build_snapshot(self.observation(provider_api="unknown"), NOW)
        self.assertEqual(snapshot["state"], "unknown")
        self.assertFalse(snapshot["capabilities"]["read_live"])

    def test_cache_freshness_and_provenance_are_explicit(self):
        snapshot = build_snapshot(self.observation(cache={
            "collected_at": "2026-11-26T11:30:00Z", "max_age_seconds": 3600,
            "source_revision": "abc123", "completeness": "partial",
        }), NOW)
        self.assertEqual(snapshot["cache"]["freshness"], "fresh")
        self.assertEqual(snapshot["cache"]["completeness"], "partial")
        self.assertEqual(snapshot["cache"]["source_revision"], "abc123")

    def test_stale_cache_is_not_live(self):
        snapshot = build_snapshot(self.observation(cache={
            "collected_at": "2026-11-26T09:00:00Z", "max_age_seconds": 60,
        }), NOW)
        self.assertEqual(snapshot["cache"]["freshness"], "stale")
        self.assertTrue(snapshot["capabilities"]["read_cached"])
        self.assertFalse(snapshot["capabilities"]["execute_mutation"])

    def proposal(self, **changes):
        value = {
            "operation_id": "op-1", "idempotency_key": "idem-1",
            "target": {"provider": "github", "repository": "owner/repo", "ref": "main"},
            "inputs": {"mode": "inspect"}, "action_class": "mutation",
            "created_at": "2026-11-26T10:00:00Z", "expires_at": "2026-11-26T13:00:00Z",
        }
        value.update(changes)
        return value

    def test_proposal_is_non_executable_and_secret_free(self):
        proposal = create_proposal(self.proposal())
        self.assertFalse(proposal["auto_execute"])
        self.assertEqual(proposal["status"], "proposed")
        with self.assertRaisesRegex(ValueError, "secret-like"):
            create_proposal(self.proposal(inputs={"api_token": "do-not-store"}))

    def test_reconnect_never_replays_mutation(self):
        proposal = create_proposal(self.proposal())
        connected = build_snapshot(self.observation(), NOW)
        result = reconcile_proposal(proposal, connected, self.proposal()["target"], NOW)
        self.assertEqual(result["decision"], "ready_for_fresh_authorization")
        self.assertFalse(result["auto_execute"])
        self.assertFalse(result["replay"])
        self.assertTrue(result["requires_fresh_authorization"])
        self.assertTrue(result["requires_precondition_recheck"])

    def test_offline_proposal_remains_deferred(self):
        proposal = create_proposal(self.proposal())
        offline = build_snapshot(self.observation(local_network="offline"), NOW)
        result = reconcile_proposal(proposal, offline, self.proposal()["target"], NOW)
        self.assertEqual(result["decision"], "deferred_offline_or_degraded")
        self.assertFalse(result["replay"])

    def test_target_drift_requires_new_plan(self):
        proposal = create_proposal(self.proposal())
        connected = build_snapshot(self.observation(), NOW)
        changed = {"provider": "github", "repository": "owner/other", "ref": "main"}
        result = reconcile_proposal(proposal, connected, changed, NOW)
        self.assertEqual(result["decision"], "replan_required")

    def test_expired_proposal_is_rejected(self):
        proposal = create_proposal(self.proposal())
        connected = build_snapshot(self.observation(), NOW)
        result = reconcile_proposal(proposal, connected, self.proposal()["target"],
                                    datetime(2026, 11, 26, 14, 0, tzinfo=timezone.utc))
        self.assertEqual(result["decision"], "expired")

    def test_naive_timestamp_is_rejected(self):
        with self.assertRaises(ValueError):
            build_snapshot(self.observation(observed_at="2026-11-26T11:59:00"), NOW)

    def test_missing_schema_version_is_rejected(self):
        payload = self.observation()
        del payload["schema_version"]
        with self.assertRaisesRegex(ValueError, "schema_version"):
            build_snapshot(payload, NOW)


if __name__ == "__main__":
    unittest.main()
