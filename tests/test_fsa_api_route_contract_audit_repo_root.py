"""CLI regression tests for repository-root-relative default inputs."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class ApiRouteAuditCliRootTests(unittest.TestCase):
    def test_default_manifests_are_resolved_from_repo_root_not_cwd(self):
        source_root = Path(__file__).resolve().parents[1]
        auditor = source_root / "scripts/fsa_api_route_contract_audit.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            uaa = root / "fsa-api/uaa/config"
            fsa = root / "fsa-api/config"
            scripts = root / "fsa-api/uaa"
            uaa.mkdir(parents=True)
            fsa.mkdir(parents=True)
            (scripts / "health.sh").write_text("#!/bin/sh\n", encoding="utf-8")
            (uaa / "routes.yml").write_text(
                "routes:\n  - path: /health\n    script: config/health.sh\n",
                encoding="utf-8",
            )
            (scripts / "config").mkdir()
            (scripts / "config/health.sh").write_text("#!/bin/sh\n", encoding="utf-8")
            (fsa / "fsa-routes.yml").write_text(
                "routes:\n  - path: /status\n    script: status.sh\n",
                encoding="utf-8",
            )
            (root / "fsa-api/status.sh").write_text("#!/bin/sh\n", encoding="utf-8")
            completed = subprocess.run(
                [
                    sys.executable,
                    str(auditor),
                    "--backend",
                    "shell2http",
                    "--repo-root",
                    str(root),
                ],
                cwd=source_root.parent,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
            report = json.loads(completed.stdout)
            self.assertEqual(report["route_count"], 2)
            self.assertEqual(report["status"], "no_declared_requirements")
            self.assertTrue(all(item["script_path_status"] == "exists" for item in report["routes"]))


if __name__ == "__main__":
    unittest.main()
