"""FSA consumer conformance checks for UAAPI Git Repo Ad-Hoc schemas."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "fsa-api" / "schema"
EXPECTED = (
    "git-repo-profile.schema.json",
    "git-repo-node-profile.schema.json",
    "git-repo-hub-inventory.schema.json",
    "git-repo-graph-edge.schema.json",
)


class GitRepoAdHocContractTests(unittest.TestCase):
    def test_shared_schemas_are_present_and_valid_json(self):
        for name in EXPECTED:
            with self.subTest(schema=name):
                data = json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))
                self.assertEqual(data.get("$schema"), "https://json-schema.org/draft/2020-12/schema")

    def test_fsa_hub_activation_is_disabled(self):
        import yaml
        config = yaml.safe_load((ROOT / "fsa-api/config/git-repo-adhoc.yml").read_text(encoding="utf-8"))
        hub = config["hub"]
        self.assertFalse(hub["activation"]["enabled"])
        self.assertEqual(hub["inventory_state"], "unknown")
        for operation in ("allow_repository_writes", "allow_workflow_dispatch", "allow_mirror_sync", "allow_deployment", "allow_propagation"):
            self.assertFalse(hub["policy"][operation])

    def test_read_only_capability_route_is_registered(self):
        routes = (ROOT / "fsa-api/config/fsa-routes.yml").read_text(encoding="utf-8")
        self.assertIn("/api/fsa/repos/hub/capabilities", routes)
        self.assertIn("core/adapters/repos/hub-capabilities.sh", routes)


if __name__ == "__main__":
    unittest.main()
