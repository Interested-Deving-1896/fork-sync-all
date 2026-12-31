"""Tests for the read-only repository rename planner."""
import json
from conftest import run_validator
def manifest():
    return {"schema_version":"1.0","operation_id":"rename-demo-001","provider":{"provider_id":"github","host":"github.com","repository_id":12345},"source":{"owner":"example-org","name":"old-name"},"target":{"owner":"example-org","name":"new-name"},"source_revision":"a"*40,"dry_run":True}
def run_plan(tmp_path,data):
    path=tmp_path/"rename.json"; path.write_text(json.dumps(data)); return run_validator("repository-rename-plan.py",str(path))
def test_emits_non_executable_plan(tmp_path):
    code,output=run_plan(tmp_path,manifest()); assert code==0
    plan=json.loads(output); assert plan["execution_enabled"] is False
    assert plan["provider_calls_performed"]==0 and plan["provider_writes_performed"]==0
    assert plan["status"]=="planned_pending_external_preflight"
def test_rejects_owner_transfer(tmp_path):
    data=manifest(); data["target"]["owner"]="other-org"; code,output=run_plan(tmp_path,data)
    assert code==1 and "owner transfer is outside" in output
def test_rejects_missing_immutable_repository_id(tmp_path):
    data=manifest(); del data["provider"]["repository_id"]; code,output=run_plan(tmp_path,data)
    assert code==1 and "provider.repository_id" in output
def test_rejects_non_dry_run(tmp_path):
    data=manifest(); data["dry_run"]=False; code,output=run_plan(tmp_path,data)
    assert code==1 and "only dry_run=true" in output
def test_rejects_raw_token(tmp_path):
    data=manifest(); data["provider"]["access_token"]="not-a-real-token"; code,output=run_plan(tmp_path,data)
    assert code==1 and "raw credentials are forbidden" in output
def test_rejects_invalid_revision(tmp_path):
    data=manifest(); data["source_revision"]="main"; code,output=run_plan(tmp_path,data)
    assert code==1 and "full 40-character" in output
