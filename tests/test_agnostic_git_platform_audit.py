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

def test_git_scan_is_revision_bound_and_excludes_untracked_files(tmp_path):
 import subprocess
 import pytest
 subprocess.run(["git","init",str(tmp_path)],check=True,capture_output=True)
 subprocess.run(["git","-C",str(tmp_path),"config","user.email","audit@example.invalid"],check=True)
 subprocess.run(["git","-C",str(tmp_path),"config","user.name","Audit Test"],check=True)
 tracked=tmp_path/"tracked.py"; tracked.write_text("print('tracked')\n")
 subprocess.run(["git","-C",str(tmp_path),"add","tracked.py"],check=True)
 subprocess.run(["git","-C",str(tmp_path),"commit","-m","fixture"],check=True,capture_output=True)
 clean=module.scan(tmp_path)
 assert clean["source"]["revision_verified"] is True
 assert clean["source"]["working_tree_clean"] is True
 assert [x["path"] for x in clean["files"]]==["tracked.py"]
 (tmp_path/"untracked.py").write_text("print('untracked')\n")
 dirty=module.scan(tmp_path)
 assert dirty["source"]["revision_verified"] is False
 assert dirty["source"]["working_tree_clean"] is False
 assert [x["path"] for x in dirty["files"]]==["tracked.py"]
 with pytest.raises(ValueError,match="must match"):
  module.scan(tmp_path,"b"*40)

def test_oversized_tracked_text_file_is_reported_as_skipped(tmp_path):
 import subprocess
 subprocess.run(["git","init",str(tmp_path)],check=True,capture_output=True)
 subprocess.run(["git","-C",str(tmp_path),"config","user.email","audit@example.invalid"],check=True)
 subprocess.run(["git","-C",str(tmp_path),"config","user.name","Audit Test"],check=True)
 huge=tmp_path/"large.py"; huge.write_text("x"*2_000_001)
 subprocess.run(["git","-C",str(tmp_path),"add","large.py"],check=True)
 subprocess.run(["git","-C",str(tmp_path),"commit","-m","large fixture"],check=True,capture_output=True)
 report=module.scan(tmp_path)
 assert report["coverage"]["files_skipped"]==1
 assert report["skipped_files"]==[{"path":"large.py","reason":"file_size_limit"}]


def test_literal_credentials_are_never_emitted_from_dispatch_or_mutation_lines():
    secrets = [
        "BearerLiteral_7f3a9c2e",
        "BasicUser:BasicPassword_91",
        "ghp_LITERALPAT_1234567890abcdef",
        "UrlUser:UrlPassword_42",
        "query_secret_83f1",
        "inline_assignment_secret_5a2d",
    ]
    sources = {
        "scripts/dispatch.sh": (
            'curl -H "Authorization: Bearer BearerLiteral_7f3a9c2e" '
            'https://example.invalid/actions/workflows/deploy.yml/dispatches\\n'
            'curl -u "BasicUser:BasicPassword_91" '
            'https://example.invalid/trigger/pipeline\\n'
            'GH_TOKEN=ghp_LITERALPAT_1234567890abcdef gh workflow run deploy.yml\\n'
            'curl "https://UrlUser:UrlPassword_42@example.invalid/dispatches?token=query_secret_83f1"\\n'
        ),
        "scripts/mutate.sh": (
            'TOKEN=inline_assignment_secret_5a2d git push origin main\\n'
        ),
    }
    report = module.analyze(sources)
    rendered = str(report)
    for secret in secrets:
        assert secret not in rendered
    for record in report["files"]:
        for site in record.get("dispatch_sites", []) + record.get("mutation_sites", []):
            assert set(site) == {"line", "category"}

def test_credential_reference_names_are_preserved_without_capturing_literals():
    source = (
        'curl -H "Authorization: Bearer $GH_TOKEN" https://example.invalid\\n'
        'value = os.environ.get("GITLAB_TOKEN")\\n'
        'value = process.env.GITHUB_TOKEN\\n'
        'value = "api_token_9988"\\n'
    )
    report = module.analyze({"scripts/reference.py": source})
    references = report["files"][0]["credential_references"]
    names = {name for item in references for name in item["reference_names_only"]}
    assert names == {"GH_TOKEN", "GITLAB_TOKEN", "GITHUB_TOKEN"}
    assert "api_token_9988" not in str(report)

