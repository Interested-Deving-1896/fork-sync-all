import importlib.util
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("credential_audit", ROOT / "scripts/credential-audit-engine.py")
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)

def record(**changes):
    r = {"id":"cred-1","platform":"github","host":"github.com","credential_type":"fine_grained_pat","owner":"automation","purpose":"sync","consumers":["repo-a"],"expires_at":"2027-06-01","evidence":{"source":"fixture","observed_at":"2026-11-29","freshness_days":7,"authentication":"valid","permissions":"verified"}}
    r.update(changes)
    return r

def inventory(*records, complete=True):
    return {"schema_version":1,"inventory_complete":complete,"warn_days":45,"credentials":list(records)}

class CredentialAuditTests(unittest.TestCase):
    def test_fresh_positive_evidence_is_healthy(self):
        self.assertEqual(ENGINE.audit_inventory(inventory(record()), date(2026,11,29))["credentials"][0]["state"], "healthy")

    def test_unknown_expiry_is_not_healthy(self):
        r=record(); r.pop("expires_at")
        report=ENGINE.audit_inventory(inventory(r), date(2026,11,29))
        self.assertEqual(report["credentials"][0]["state"], "unknown")
        self.assertTrue(report["renewal_plan"][0]["blocked"])

    def test_stale_and_incomplete_inventory_fail_closed(self):
        r=record(); r["evidence"]["observed_at"]="2026-11-01"
        self.assertEqual(ENGINE.audit_inventory(inventory(r), date(2026,11,29))["credentials"][0]["state"], "stale")
        self.assertEqual(ENGINE.audit_inventory(inventory(record(),complete=False), date(2026,11,29))["credentials"][0]["state"], "unknown")

    def test_expiry_and_permissions(self):
        a=record(id="expired",expires_at="2026-11-01")
        b=record(id="soon",expires_at="2026-12-10")
        states=[x["state"] for x in ENGINE.audit_inventory(inventory(a,b),date(2026,11,29))["credentials"]]
        self.assertEqual(states, ["invalid","expiring"])
        c=record(evidence={**record()["evidence"],"permissions":"insufficient"})
        self.assertEqual(ENGINE.audit_inventory(inventory(c),date(2026,11,29))["credentials"][0]["state"], "blocked")

    def test_secret_fields_and_duplicate_ids_rejected(self):
        with self.assertRaisesRegex(ENGINE.InventoryError, "secret-bearing"):
            ENGINE.audit_inventory(inventory(record(token_value="never-store")),date(2026,11,29))
        with self.assertRaisesRegex(ENGINE.InventoryError, "duplicate"):
            ENGINE.audit_inventory(inventory(record(),record()),date(2026,11,29))

    def test_invalid_auth_is_not_healthy_and_no_mutation_occurs(self):
        c=record(evidence={**record()["evidence"],"authentication":"invalid"})
        report=ENGINE.audit_inventory(inventory(c),date(2026,11,29))
        self.assertEqual(report["credentials"][0]["state"], "invalid")
        self.assertFalse(report["mutation_performed"])

if __name__ == "__main__":
    unittest.main()
