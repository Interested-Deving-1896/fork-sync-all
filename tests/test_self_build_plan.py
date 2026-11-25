"""Offline contract tests for Repository Intelligence → Self-Build planning."""
from __future__ import annotations

import copy
import unittest

from scripts.self_build_plan import PlanError, build_plan


def fixture() -> dict:
    return {
        "schema_version": "1.0",
        "read_only": True,
        "scope_id": "fixture://fsa-self-build",
        "observed_at": "2026-11-25T00:00:00Z",
        "coverage": {"complete": True, "pages_observed": 1, "pages_expected": 1},
        "provider_capabilities": {"code_search": "fixture"},
        "repositories": [
            {
                "component_id": "core",
                "identity": {
                    "provider": "github", "instance": "https://github.com",
                    "namespace": "Interested-Deving-1896", "name": "fsa-core",
                    "immutable_id": "repo:1001", "canonical_url": "https://github.com/Interested-Deving-1896/fsa-core",
                },
                "revision": {"ref": "main", "commit_sha": "a" * 40},
                "dependencies": [],
                "license_status": "approved",
                "provenance_status": "verified",
                "freshness": "current",
                "evidence_refs": ["fixture:core"],
            },
            {
                "component_id": "cli",
                "identity": {
                    "provider": "github", "instance": "https://github.com",
                    "namespace": "Interested-Deving-1896", "name": "fsa-cli",
                    "immutable_id": "repo:1002", "canonical_url": "https://github.com/Interested-Deving-1896/fsa-cli",
                },
                "revision": {"ref": "v1.2.0", "commit_sha": "b" * 40},
                "dependencies": ["core"],
                "license_status": "identified",
                "provenance_status": "verified",
                "freshness": "current",
                "evidence_refs": ["fixture:cli"],
            },
        ],
    }


class SelfBuildPlanTests(unittest.TestCase):
    def test_plan_is_deterministic_and_dependency_ordered(self) -> None:
        data = fixture()
        first = build_plan(data, ["cli", "core"], "linux-x86_64")
        second = build_plan(copy.deepcopy(data), ["core", "cli"], "linux-x86_64")
        self.assertEqual(first, second)
        self.assertEqual(first["component_order"], ["core", "cli"])
        self.assertTrue(first["plan_id"].startswith("sha256:"))

    def test_plan_is_explicitly_non_executable(self) -> None:
        plan = build_plan(fixture(), ["core"], "fixture-target")
        self.assertFalse(plan["execution"]["authorized"])
        self.assertFalse(plan["execution"]["execution_permitted"])
        self.assertFalse(plan["execution"]["repository_content_execution"])
        self.assertFalse(plan["execution"]["repository_writes"])
        self.assertFalse(plan["execution"]["workflow_dispatch"])
        self.assertFalse(plan["execution"]["publication"])
        self.assertFalse(plan["execution"]["deployment"])

    def test_incomplete_or_non_read_only_discovery_is_rejected(self) -> None:
        data = fixture()
        data["coverage"]["complete"] = False
        with self.assertRaises(PlanError):
            build_plan(data, ["core"], "target")
        data = fixture()
        data["read_only"] = False
        with self.assertRaises(PlanError):
            build_plan(data, ["core"], "target")

    def test_unpinned_or_stale_source_is_rejected(self) -> None:
        data = fixture()
        data["repositories"][0]["revision"]["commit_sha"] = "main"
        with self.assertRaises(PlanError):
            build_plan(data, ["core"], "target")
        data = fixture()
        data["repositories"][0]["freshness"] = "stale"
        with self.assertRaises(PlanError):
            build_plan(data, ["core"], "target")

    def test_unknown_license_or_provenance_is_rejected(self) -> None:
        data = fixture()
        data["repositories"][0]["license_status"] = "unknown"
        with self.assertRaises(PlanError):
            build_plan(data, ["core"], "target")
        data = fixture()
        data["repositories"][0]["provenance_status"] = "unverified"
        with self.assertRaises(PlanError):
            build_plan(data, ["core"], "target")

    def test_missing_dependency_and_cycle_are_rejected(self) -> None:
        data = fixture()
        data["repositories"][1]["dependencies"] = ["missing"]
        with self.assertRaises(PlanError):
            build_plan(data, ["core", "cli"], "target")
        data = fixture()
        data["repositories"][0]["dependencies"] = ["cli"]
        with self.assertRaises(PlanError):
            build_plan(data, ["core", "cli"], "target")

    def test_ambiguous_identity_and_duplicate_components_are_rejected(self) -> None:
        data = fixture()
        del data["repositories"][0]["identity"]["immutable_id"]
        with self.assertRaises(PlanError):
            build_plan(data, ["core"], "target")
        data = fixture()
        data["repositories"].append(copy.deepcopy(data["repositories"][0]))
        with self.assertRaises(PlanError):
            build_plan(data, ["core"], "target")


if __name__ == "__main__":
    unittest.main()
