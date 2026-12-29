import importlib.util
import json
import math
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADAPTER_PATH = ROOT / "scripts" / "adapters" / "gitlab_ci_quota_observation.py"
SPEC = importlib.util.spec_from_file_location("gitlab_ci_quota_observation", ADAPTER_PATH)
ADAPTER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ADAPTER)


def snapshot():
    return {
        "schema_version": 1,
        "platform": "gitlab",
        "namespace": "openos-project",
        "namespace_id": "13853092",
        "resource": "ci_compute_minutes",
        "unit": "minutes",
        "window": "monthly",
        "usage_month": "2026-12-01",
        "observed_at": "2026-12-29T15:00:00Z",
        "limit": 400,
        "used": 125,
        "remaining": 275,
        "shared_runner_minutes_limit": 400,
        "extra_shared_runner_minutes_limit": 0,
        "project_attribution": {
            "file": "ci-quota-usage.csv",
            "projects_reported": 3,
            "summed_project_minutes": 125,
            "is_namespace_quota": False,
        },
        "source_reference": "https://gitlab.com/api/graphql",
        "provider_native_id": "13853092",
        "confidence": "provider_reported",
    }


class GitLabCIQuotaAdapterTests(unittest.TestCase):
    def test_emits_one_namespace_level_quota_observation(self):
        result = ADAPTER.convert(snapshot())
        observations = result["observations"]
        self.assertEqual(len(observations), 1)
        item = observations[0]
        self.assertEqual(item["resource"], "ci_compute_minutes")
        self.assertEqual(item["namespace"], "openos-project")
        self.assertIsNone(item["project"])
        self.assertEqual(item["limit"], 400)
        self.assertEqual(item["used"], 125)
        self.assertEqual(item["remaining"], 275)

    def test_project_attribution_is_not_recast_as_project_quota(self):
        data = snapshot()
        data["project_attribution"]["summed_project_minutes"] = 999999
        item = ADAPTER.convert(data)["observations"][0]
        self.assertEqual(item["used"], 125)
        self.assertIsNone(item["project"])

    def test_unknown_namespace_usage_fails_closed(self):
        data = snapshot()
        data["used"] = None
        data["remaining"] = None
        item = ADAPTER.convert(data)["observations"][0]
        self.assertIsNone(item["used"])
        self.assertIsNone(item["remaining"])

    def test_rejects_project_attribution_mislabeled_as_quota(self):
        data = snapshot()
        data["project_attribution"]["is_namespace_quota"] = True
        with self.assertRaises(ValueError):
            ADAPTER.convert(data)

    def test_rejects_mismatched_remaining_balance(self):
        data = snapshot()
        data["remaining"] = 274
        with self.assertRaises(ValueError):
            ADAPTER.convert(data)

    def test_rejects_non_finite_and_boolean_values(self):
        for value in (float("nan"), float("inf"), True, "400"):
            data = snapshot()
            data["limit"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                ADAPTER.convert(data)

    def test_rejects_missing_namespace_identity(self):
        data = snapshot()
        data["namespace_id"] = ""
        with self.assertRaises(ValueError):
            ADAPTER.convert(data)

    def test_cli_writes_normalized_observation(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "snapshot.json"
            source.write_text(json.dumps(snapshot()), encoding="utf-8")
            import subprocess
            import sys
            result = subprocess.run(
                [sys.executable, str(ADAPTER_PATH), "--input", str(source)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["observations"][0]["platform"], "gitlab")


if __name__ == "__main__":
    unittest.main()
