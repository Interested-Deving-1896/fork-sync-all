"""Adversarial offline tests for FSA trust-bundle lifecycle contracts."""
from datetime import datetime, timedelta, timezone
import unittest

from scripts.fsa_trust_bundle import (
    TrustBundle, TrustBundleCache, TrustBundleDenied, validate_transition,
)


NOW = datetime(2026, 12, 8, 20, 0, tzinfo=timezone.utc)


def stamp(delta):
    return (NOW + delta).isoformat().replace("+00:00", "Z")


def key(key_id="key-a", state="active", public="a" * 64):
    return {
        "key_id": key_id,
        "algorithm": "Ed25519",
        "public_key_hex": public,
        "not_before": stamp(timedelta(days=-1)),
        "not_after": stamp(timedelta(days=30)),
        "state": state,
    }


def bundle(sequence=1, keys=None, revocations=None, **overrides):
    value = {
        "schema_version": "1.0.0",
        "bundle_id": f"bundle-{sequence}",
        "issuer": "offline-test-issuer",
        "sequence": sequence,
        "generated_at": stamp(timedelta(minutes=-1)),
        "valid_from": stamp(timedelta(days=-1)),
        "valid_until": stamp(timedelta(days=1)),
        "keys": keys if keys is not None else [key()],
        "revocations": revocations if revocations is not None else [],
    }
    value.update(overrides)
    return value


class TrustBundleParsingTests(unittest.TestCase):
    def test_parses_valid_bundle_and_computes_stable_digest(self):
        first = TrustBundle.parse(bundle())
        second = TrustBundle.parse(bundle())
        self.assertEqual(first.digest, second.digest)
        self.assertEqual(first.keys[0].key_id, "key-a")

    def test_rejects_unknown_or_missing_top_level_fields(self):
        value = bundle()
        value["unexpected"] = True
        with self.assertRaisesRegex(TrustBundleDenied, "unknown"):
            TrustBundle.parse(value)
        value = bundle()
        del value["issuer"]
        with self.assertRaises(TrustBundleDenied):
            TrustBundle.parse(value)

    def test_rejects_boolean_sequence(self):
        with self.assertRaisesRegex(TrustBundleDenied, "positive integer"):
            TrustBundle.parse(bundle(sequence=True))

    def test_rejects_duplicate_key_ids(self):
        with self.assertRaisesRegex(TrustBundleDenied, "duplicate key_id"):
            TrustBundle.parse(bundle(keys=[key(), key()]))

    def test_rejects_unsupported_algorithm_and_bad_public_key(self):
        value = bundle()
        value["keys"][0]["algorithm"] = "RSA"
        with self.assertRaisesRegex(TrustBundleDenied, "unsupported"):
            TrustBundle.parse(value)
        value = bundle()
        value["keys"][0]["public_key_hex"] = "A" * 64
        with self.assertRaisesRegex(TrustBundleDenied, "32-byte"):
            TrustBundle.parse(value)

    def test_rejects_naive_timestamps(self):
        value = bundle()
        value["generated_at"] = "2026-12-08T20:00:00"
        with self.assertRaisesRegex(TrustBundleDenied, "timezone"):
            TrustBundle.parse(value)

    def test_rejects_invalid_bundle_and_key_windows(self):
        value = bundle(valid_until=stamp(timedelta(days=-2)))
        with self.assertRaisesRegex(TrustBundleDenied, "validity"):
            TrustBundle.parse(value)
        value = bundle()
        value["keys"][0]["not_after"] = value["keys"][0]["not_before"]
        with self.assertRaisesRegex(TrustBundleDenied, "key validity"):
            TrustBundle.parse(value)

    def test_revocation_must_match_revoked_key_state(self):
        value = bundle(revocations=[{
            "key_id": "key-a", "revoked_at": stamp(timedelta(minutes=-2)),
            "reason": "compromised", "sequence": 1,
        }])
        with self.assertRaisesRegex(TrustBundleDenied, "revocation must refer"):
            TrustBundle.parse(value)

    def test_revoked_key_requires_append_only_record(self):
        value = bundle(keys=[key(state="revoked")])
        with self.assertRaisesRegex(TrustBundleDenied, "must agree"):
            TrustBundle.parse(value)

    def test_revocation_sequence_must_be_bounded(self):
        value = bundle(
            sequence=1, keys=[key(state="revoked")],
            revocations=[{
                "key_id": "key-a", "revoked_at": stamp(timedelta(minutes=-2)),
                "reason": "compromised", "sequence": 2,
            }],
        )
        with self.assertRaisesRegex(TrustBundleDenied, "sequence is invalid"):
            TrustBundle.parse(value)

    def test_rejects_non_string_key_state_without_type_error(self):
        value = bundle()
        value["keys"][0]["state"] = []
        with self.assertRaisesRegex(TrustBundleDenied, "lifecycle state"):
            TrustBundle.parse(value)

    def test_rejects_future_dated_revocation(self):
        value = bundle(
            keys=[key(state="revoked")],
            revocations=[{
                "key_id": "key-a", "revoked_at": stamp(timedelta(minutes=1)),
                "reason": "compromised", "sequence": 1,
            }],
        )
        with self.assertRaisesRegex(TrustBundleDenied, "revocation timestamp"):
            TrustBundle.parse(value)


class TrustBundleFreshnessTests(unittest.TestCase):
    def test_cache_installs_fresh_bundle_and_returns_active_key(self):
        cache = TrustBundleCache(max_age=timedelta(hours=1))
        digest = cache.install(bundle(), NOW)
        self.assertTrue(digest.startswith("sha256:"))
        self.assertEqual(cache.active_key("key-a", NOW).state, "active")

    def test_identical_install_is_idempotent(self):
        cache = TrustBundleCache(max_age=timedelta(hours=1))
        first = cache.install(bundle(), NOW)
        self.assertEqual(cache.install(bundle(), NOW), first)

    def test_rejects_stale_expired_and_future_generated_bundles(self):
        cache = TrustBundleCache(max_age=timedelta(minutes=5))
        stale = bundle(generated_at=stamp(timedelta(hours=-1)))
        with self.assertRaisesRegex(TrustBundleDenied, "stale"):
            cache.install(stale, NOW)
        expired = bundle(valid_until=stamp(timedelta(seconds=-30)))
        with self.assertRaisesRegex(TrustBundleDenied, "stale"):
            cache.install(expired, NOW)
        future = bundle(generated_at=stamp(timedelta(minutes=1)))
        with self.assertRaisesRegex(TrustBundleDenied, "stale"):
            cache.install(future, NOW)

    def test_rejects_not_yet_valid_bundle(self):
        value = bundle(valid_from=stamp(timedelta(minutes=1)))
        with self.assertRaisesRegex(TrustBundleDenied, "not yet valid"):
            TrustBundleCache(max_age=timedelta(hours=1)).install(value, NOW)

    def test_missing_or_retired_key_is_denied(self):
        cache = TrustBundleCache(max_age=timedelta(hours=1))
        cache.install(bundle(keys=[key(state="retired")]), NOW)
        with self.assertRaisesRegex(TrustBundleDenied, "not currently active"):
            cache.active_key("key-a", NOW)
        with self.assertRaisesRegex(TrustBundleDenied, "unknown"):
            cache.active_key("missing", NOW)


class TrustBundleTransitionTests(unittest.TestCase):
    def test_rotation_adds_new_key_and_retires_old_key(self):
        old = TrustBundle.parse(bundle())
        rotated = TrustBundle.parse(bundle(
            sequence=2,
            keys=[key(state="retired"), key("key-b", public="b" * 64)],
        ))
        validate_transition(old, rotated)

    def test_revocation_is_terminal_and_append_only(self):
        old = TrustBundle.parse(bundle())
        revoked = TrustBundle.parse(bundle(
            sequence=2,
            keys=[key(state="revoked")],
            revocations=[{
                "key_id": "key-a", "revoked_at": stamp(timedelta(minutes=-2)),
                "reason": "key compromised", "sequence": 2,
            }],
        ))
        validate_transition(old, revoked)
        resurrected = TrustBundle.parse(bundle(
            sequence=3, keys=[key(state="active")],
        ))
        with self.assertRaisesRegex(TrustBundleDenied, "lifecycle transition"):
            validate_transition(revoked, resurrected)

    def test_rejects_bundle_sequence_rollback_and_same_sequence_equivocation(self):
        old = TrustBundle.parse(bundle(sequence=2))
        for candidate in (bundle(sequence=1), bundle(sequence=2, bundle_id="different")):
            with self.assertRaisesRegex(TrustBundleDenied, "rollback"):
                validate_transition(old, TrustBundle.parse(candidate))

    def test_rejects_key_material_or_validity_rewrite(self):
        old = TrustBundle.parse(bundle())
        changed = key(public="c" * 64)
        with self.assertRaisesRegex(TrustBundleDenied, "identity or validity"):
            validate_transition(old, TrustBundle.parse(bundle(sequence=2, keys=[changed])))

    def test_rejects_removal_of_key_or_revocation_history(self):
        old = TrustBundle.parse(bundle(
            sequence=2, keys=[key(state="revoked")],
            revocations=[{
                "key_id": "key-a", "revoked_at": stamp(timedelta(minutes=-2)),
                "reason": "compromised", "sequence": 2,
            }],
        ))
        removed_key = TrustBundle.parse(bundle(sequence=3, keys=[key("key-b", public="b" * 64)]))
        with self.assertRaisesRegex(TrustBundleDenied, "cannot be removed"):
            validate_transition(old, removed_key)
        rewritten = TrustBundle.parse(bundle(
            sequence=3, keys=[key(state="revoked")],
            revocations=[{
                "key_id": "key-a", "revoked_at": stamp(timedelta(minutes=-2)),
                "reason": "different reason", "sequence": 2,
            }],
        ))
        with self.assertRaisesRegex(TrustBundleDenied, "cannot be removed or rewritten"):
            validate_transition(old, rewritten)

    def test_cache_rejects_rollback_and_accepts_monotonic_rotation(self):
        cache = TrustBundleCache(max_age=timedelta(hours=1))
        cache.install(bundle(), NOW)
        with self.assertRaisesRegex(TrustBundleDenied, "rollback"):
            cache.install(bundle(sequence=1, bundle_id="equivocation"), NOW)
        rotated = bundle(
            sequence=2,
            keys=[key(state="retired"), key("key-b", public="b" * 64)],
        )
        cache.install(rotated, NOW)
        self.assertEqual(cache.active_key("key-b", NOW).key_id, "key-b")


if __name__ == "__main__":
    unittest.main()
