import copy
import unittest

from fsa.agnostic_git_bdfs_namespace_engine import (
    RoutingError,
    assert_no_side_effects,
    plan_routes,
)

SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40


def snapshot():
    return {
        "schema_version": "1.0",
        "operation_id": "op-001",
        "source_revision": SHA_C,
        "repository": {
            "provider": "github",
            "instance": "https://github.com",
            "id": "repo-42",
            "namespace": "owner",
            "name": "project",
        },
        "branch_refs": [
            {"ref": "refs/heads/main", "commit_sha": SHA_A},
            {"ref": "refs/heads/feature/review", "commit_sha": SHA_B},
        ],
        "reviews": [
            {
                "id": "pull-17",
                "state": "open",
                "base_ref": "refs/heads/main",
                "base_sha": SHA_A,
                "head_ref": "refs/heads/feature/review",
                "head_sha": SHA_B,
            }
        ],
    }


class RoutingTests(unittest.TestCase):
    def test_branch_refs_dwarfs_and_review_btrfs(self):
        plan = plan_routes(snapshot())
        routes = {(r["object_type"], r["object_id"]): r for r in plan["routes"]}
        self.assertEqual(routes[("git_branch_ref", "refs/heads/main")]["pipeline"], "dwarfs")
        self.assertEqual(routes[("git_branch_ref", "refs/heads/feature/review")]["pipeline"], "dwarfs")
        review = routes[("pull_request", "github:pull-17")]
        self.assertEqual(review["pipeline"], "btrfs")
        self.assertEqual(review["representation"], "isolated_cow_review_workspace")

    def test_review_head_branch_does_not_override_branch_routing(self):
        plan = plan_routes(snapshot())
        head_ref = "refs/heads/feature/review"
        self.assertEqual(
            next(r for r in plan["routes"] if r["object_id"] == head_ref)["pipeline"],
            "dwarfs",
        )
        self.assertEqual(
            next(r for r in plan["routes"] if r["object_id"] == "github:pull-17")["pipeline"],
            "btrfs",
        )

    def test_workspace_identity_isolated_by_provider_instance(self):
        first = plan_routes(snapshot())
        data = snapshot()
        data["repository"]["instance"] = "https://github.enterprise.example"
        second = plan_routes(data)
        first_workspace = next(r for r in first["routes"] if r["object_type"] == "pull_request")["workspace_id"]
        second_workspace = next(r for r in second["routes"] if r["object_type"] == "pull_request")["workspace_id"]
        self.assertNotEqual(first_workspace, second_workspace)

    def test_rejects_malformed_git_branch_refs(self):
        for ref in (
            "refs/heads/feature..escape",
            "refs/heads/.hidden",
            "refs/heads/feature/",
            "refs/heads/feature name",
            "refs/heads/feature.lock",
            "refs/heads/feature\\\\name",
        ):
            with self.subTest(ref=ref):
                data = snapshot()
                data["branch_refs"][0]["ref"] = ref
                with self.assertRaises(RoutingError):
                    plan_routes(data)

    def test_rejects_whitespace_normalized_branch_ref(self):
        data = snapshot()
        data["branch_refs"][0]["ref"] = " refs/heads/main"
        with self.assertRaises(RoutingError):
            plan_routes(data)
    def test_deterministic_digest_and_order(self):
        first = plan_routes(snapshot())
        second = plan_routes(copy.deepcopy(snapshot()))
        self.assertEqual(first, second)
        self.assertEqual(first["plan_sha256"], second["plan_sha256"])

    def test_closed_review_is_archived_btrfs_workspace(self):
        data = snapshot()
        data["reviews"][0]["state"] = "closed"
        route = next(r for r in plan_routes(data)["routes"] if r["object_type"] == "pull_request")
        self.assertEqual(route["pipeline"], "btrfs")
        self.assertTrue(route["archive_only"])
        self.assertFalse(route["workspace_writable"])

    def test_merged_requires_verified_merge_evidence(self):
        data = snapshot()
        data["reviews"][0].update({"state": "merged", "merge_commit_sha": SHA_C})
        with self.assertRaises(RoutingError):
            plan_routes(data)
        data["reviews"][0]["merge_verified"] = True
        route = next(r for r in plan_routes(data)["routes"] if r["object_type"] == "pull_request")
        self.assertEqual(route["branch_reconciliation"], "separate_verified_dwarfs_step")

    def test_rejects_invalid_provider(self):
        data = snapshot()
        data["repository"]["provider"] = "unknown"
        with self.assertRaises(RoutingError):
            plan_routes(data)

    def test_rejects_provider_mismatch(self):
        data = snapshot()
        data["reviews"][0]["provider"] = "gitlab"
        with self.assertRaises(RoutingError):
            plan_routes(data)

    def test_rejects_non_branch_ref(self):
        data = snapshot()
        data["branch_refs"][0]["ref"] = "refs/tags/v1"
        with self.assertRaises(RoutingError):
            plan_routes(data)

    def test_rejects_duplicate_refs_and_review_ids(self):
        data = snapshot()
        data["branch_refs"].append(copy.deepcopy(data["branch_refs"][0]))
        with self.assertRaises(RoutingError):
            plan_routes(data)
        data = snapshot()
        data["reviews"].append(copy.deepcopy(data["reviews"][0]))
        with self.assertRaises(RoutingError):
            plan_routes(data)

    def test_rejects_short_or_malformed_shas(self):
        data = snapshot()
        data["branch_refs"][0]["commit_sha"] = "abc"
        with self.assertRaises(RoutingError):
            plan_routes(data)

    def test_rejects_unsupported_review_state(self):
        data = snapshot()
        data["reviews"][0]["state"] = "unknown"
        with self.assertRaises(RoutingError):
            plan_routes(data)

    def test_no_side_effects_are_declared(self):
        plan = plan_routes(snapshot())
        assert_no_side_effects(plan)
        self.assertFalse(any(plan["side_effects"].values()))
        plan["side_effects"]["storage_mutations"] = True
        with self.assertRaises(RoutingError):
            assert_no_side_effects(plan)

    def test_refuses_execution_mode_other_than_offline(self):
        plan = plan_routes(snapshot())
        plan["execution"] = "execute"
        with self.assertRaises(RoutingError):
            assert_no_side_effects(plan)


if __name__ == "__main__":
    unittest.main()
