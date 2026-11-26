from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "validate_self_build_operation_pipeline",
    ROOT / "scripts" / "validate-self-build-operation-pipeline.py",
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
MANIFEST = json.loads(
    (ROOT / "config" / "self-build-operation-pipeline.json").read_text()
)


def test_canonical_self_build_operation_manifest_is_valid():
    assert MODULE.validate(MANIFEST) == []


def test_audit_and_plan_cannot_write_or_dispatch():
    broken = json.loads(json.dumps(MANIFEST))
    broken["modes"]["plan"]["dispatches"] = True
    assert any("plan mode must explicitly prohibit dispatches" in e
               for e in MODULE.validate(broken))


def test_full_chain_flush_membership_is_not_implicit():
    broken = json.loads(json.dumps(MANIFEST))
    broken["full_chain_flush_member"] = True
    assert any("must not implicitly join Full Chain Flush" in e
               for e in MODULE.validate(broken))


def test_new_registered_stage_requires_real_workflow_binding():
    broken = json.loads(json.dumps(MANIFEST))
    broken["stages"][0]["status"] = "registered"
    assert any("registered/verified stage requires a workflow binding" in e
               for e in MODULE.validate(broken))


def test_dependency_cycles_are_rejected():
    broken = json.loads(json.dumps(MANIFEST))
    broken["stages"][0]["depends_on"] = ["reconcile-report"]
    assert any("dependency cycle detected" in e for e in MODULE.validate(broken))


def test_publish_and_deploy_have_separate_authorization():
    broken = json.loads(json.dumps(MANIFEST))
    broken["modes"]["publish_deploy_mirror"]["requires_separate_explicit_authorization"] = False
    assert any("publish/deploy/mirror must require separate authorization" in e
               for e in MODULE.validate(broken))
