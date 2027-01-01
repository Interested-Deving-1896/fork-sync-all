import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("a11y_contract", ROOT / "scripts/validate-accessibility-integration.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

def docs():
    return MODULE.load(MODULE.CONTRACT), {}, {}

def test_contract_validates():
    assert MODULE.validate(*docs()) == []

def test_capture_is_disabled_by_default():
    contract, targets, fixtures = docs()
    contract["consumers"]["capture"]["defaults"]["live_view"] = True
    assert any("capture default live_view" in e for e in MODULE.validate(contract, targets, fixtures))

def test_repository_write_is_rejected():
    contract, targets, fixtures = docs()
    contract["actions"][0]["writes_repository"] = True
    assert any("must not write" in e for e in MODULE.validate(contract, targets, fixtures))

def test_unknown_target_is_not_pass():
    contract, targets, fixtures = docs()
    contract["status_policy"]["unknown_target_is_not_pass"] = False
    assert any("unknown target must never pass" in e for e in MODULE.validate(contract, targets, fixtures))

def test_live_view_security_gates_are_required():
    contract, targets, fixtures = docs()
    contract["consumers"]["capture"]["live_view_requires"].remove("explicit_consent")
    assert any("missing security gates" in e for e in MODULE.validate(contract, targets, fixtures))


def test_sogi123_is_declared_as_offline_metadata_validation():
    contract, targets, fixtures = docs()
    action = next(a for a in contract["actions"] if a["id"] == "sogi123-resource-catalog")
    assert action["method"] == "metadata-validation"
    assert action["writes_repository"] is False

def test_dripa_is_declared_as_offline_metadata_validation():
    contract, targets, fixtures = docs()
    action = next(a for a in contract["actions"] if a["id"] == "dripa-policy-catalog")
    assert action["owner"] == "agnostic-dripa-engine"
    assert action["method"] == "metadata-validation"
    assert action["enabled"] is True
    assert action["writes_repository"] is False
