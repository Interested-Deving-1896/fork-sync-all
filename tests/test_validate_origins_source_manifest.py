"""Offline tests for the FSA Origins source manifest validator."""
import copy, json
from conftest import run_validator
def valid_manifest():
    revision="a"*40; blob="b"*40; commit="c"*40
    return {"schema_version":"1.0.0","manifest_version":"1.0.0","generated_at":"2026-12-29T00:00:00Z","inventory_source":{"repository":"Interested-Deving-1896/btrfs-dwarfs-framework","ref":"main","commit":commit,"tree_sha":"d"*40,"gitmodules_blob_sha":blob,"readme_origins_status":"no_upstream_influences_recorded","note":"Pinned submodule inventory only; unresolved metadata is intentionally null."},"sources":[{"source_id":"integrations.example","canonical_upstream_url":"https://github.com/example/project.git","source_host":"github.com","source_kind":"git_submodule","owning_project":"btrfs-dwarfs-framework","consumer_repository":"Interested-Deving-1896/btrfs-dwarfs-framework","submodule_path":"integrations/example","pinned_revision":revision,"branch":None,"tag":None,"working_repository_url":None,"mirror_destinations":[],"adapter_path":None,"license_spdx":None,"supported_platforms":[],"supported_architectures":[],"artifact_roles":["upstream_source"],"lifecycle":"needs_review","evidence":{"repository":"Interested-Deving-1896/btrfs-dwarfs-framework","commit":commit,"path":".gitmodules","blob_sha":blob,"gitlink_sha":revision}}]}
def run(tmp_path,data):
    path=tmp_path/"manifest.json"; path.write_text(json.dumps(data),encoding="utf-8")
    return run_validator("validate-origins-source-manifest.py",str(path))
def test_accepts_pinned_inventory_with_explicit_unknowns(tmp_path):
    code,out=run(tmp_path,valid_manifest()); assert code==0 and "1 pinned source" in out
def test_rejects_mutable_revision(tmp_path):
    data=valid_manifest(); data["sources"][0]["pinned_revision"]="main"; code,out=run(tmp_path,data); assert code==1 and "pinned_revision" in out
def test_rejects_host_mismatch(tmp_path):
    data=valid_manifest(); data["sources"][0]["source_host"]="gitlab.com"; code,out=run(tmp_path,data); assert code==1 and "source_host" in out
def test_rejects_gitlink_evidence_mismatch(tmp_path):
    data=valid_manifest(); data["sources"][0]["evidence"]["gitlink_sha"]="e"*40; code,out=run(tmp_path,data); assert code==1 and "gitlink_sha" in out
def test_rejects_duplicate_source_identity(tmp_path):
    data=valid_manifest(); data["sources"].append(copy.deepcopy(data["sources"][0])); code,out=run(tmp_path,data); assert code==1 and "duplicate source_id" in out
def test_rejects_path_traversal(tmp_path):
    data=valid_manifest(); data["sources"][0]["adapter_path"]="integrations/../secrets"; code,out=run(tmp_path,data); assert code==1 and "safe repository-relative path" in out
def test_rejects_accepted_source_without_review_evidence(tmp_path):
    data=valid_manifest(); data["sources"][0]["lifecycle"]="accepted"; code,out=run(tmp_path,data); assert code==1 and "validated/accepted sources require" in out
def test_rejects_unknown_fields(tmp_path):
    data=valid_manifest(); data["sources"][0]["unexpected"]="ignored?"; code,out=run(tmp_path,data); assert code==1 and "unexpected" in out
