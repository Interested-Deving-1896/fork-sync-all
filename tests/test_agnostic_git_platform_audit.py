import importlib.util
from pathlib import Path

SCRIPT=Path(__file__).resolve().parents[1]/"scripts"/"agnostic-git-platform-audit.py"
SPEC=importlib.util.spec_from_file_location("platform_audit",SCRIPT)
module=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)

def test_workflow_events_dispatch_and_writer_sites_are_inventory_only():
 report=module.analyze({
  ".github/workflows/build.yml":"on:\n  push:\n  workflow_dispatch:\njobs:\n  deploy:\n    steps:\n      - run: gh workflow run deploy.yml\n",
  "scripts/deploy.sh":"git push --force-with-lease origin main\n",
 },"a"*40)
 workflow=report["files"][0]
 assert workflow["events"]==["push","workflow_dispatch"]
 assert report["coverage"]["dispatch_sites"]==1
 assert report["coverage"]["potential_mutation_sites"]>=1
 assert report["safety"]["provider_requests"]==0
 assert report["safety"]["mutations_performed"]==0
 assert report["status"]=="incomplete_static_inventory"

def test_missing_and_dynamic_edges_never_become_complete():
 report=module.analyze({"workflow.yml":"uses: ./missing.yml\nrun: gh workflow run $WORKFLOW\n"})
 assert report["coverage"]["complete"] is False
 assert report["coverage"]["unresolved_static_edges"]==1
 assert report["coverage"]["dynamic_or_unresolved_edges"]>=1
 assert report["remediation_execution"]=="none"
 assert all(x["status"]=="blocked_target_and_authorization_unverified" for x in report["remediation_plan"])

def test_credential_values_are_never_emitted():
 report=module.analyze({"x.sh":'curl -H "Authorization: Bearer $GH_TOKEN" https://example.invalid\n'})
 rendered=str(report)
 assert "GH_TOKEN" in rendered
 assert "$GH_TOKEN" not in rendered
 assert "Bearer $GH_TOKEN" not in rendered

def test_empty_inventory_is_explicitly_incomplete():
 report=module.analyze({})
 assert report["coverage"]["files_scanned"]==0
 assert report["coverage"]["complete"] is False
 assert report["status"]=="incomplete_static_inventory"

def test_nested_workflow_dispatch_inputs_are_not_reported_as_events():
 report=module.analyze({".github/workflows/x.yml":"on:\n  workflow_dispatch:\n    inputs:\n      mode:\n        required: true\n  schedule:\n    - cron: '0 1 * * *'\njobs:\n  test: {}\n"})
 assert report["files"][0]["events"]==["schedule","workflow_dispatch"]

def test_output_path_cannot_write_into_scanned_repository():
 import subprocess, sys, tempfile
 from pathlib import Path
 root=Path(tempfile.mkdtemp())
 result=subprocess.run([sys.executable,str(SCRIPT),"--root",str(root),"--output",str(root/"report.json")],capture_output=True,text=True)
 assert result.returncode != 0
 assert "outside the scanned repository root" in result.stderr
