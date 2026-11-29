"""Tests for provider registry and ownership policy validation."""
import json
from conftest import run_validator

def fixtures():
    registry = {"schema_version":"1.0","providers":[{"provider_id":"gitlab-mirror","provider_type":"git","host":"gitlab.com","enabled":False,"capabilities":["discover","read"]}]}
    policies = {"schema_version":"1.0","policies":[{"policy_id":"mirror-plan","provider_id":"gitlab-mirror","direction":"to_vendor","authority":"fsa_canonical","object_scope":["repository:demo"],"allow_mutation":False,"approval_required":True,"conflict_strategy":"reject"}]}
    return registry, policies

def run(tmp_path, registry, policies):
    rp, pp = tmp_path/"registry.json", tmp_path/"policies.json"
    rp.write_text(json.dumps(registry)); pp.write_text(json.dumps(policies))
    return run_validator("vendor-config-validate.py","--registry",str(rp),"--policies",str(pp))

def test_valid_disabled_provider_and_policy(tmp_path):
    code, output = run(tmp_path, *fixtures())
    assert code == 0
    assert '"execution_enabled": false' in output

def test_rejects_unregistered_provider(tmp_path):
    registry, policies = fixtures()
    policies["policies"][0]["provider_id"] = "unknown-forge"
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "not registered" in output

def test_rejects_implicit_authority(tmp_path):
    registry, policies = fixtures()
    policies["policies"][0]["authority"] = "guess"
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "authority must be explicit" in output

def test_rejects_conflict_overwrite_strategy(tmp_path):
    registry, policies = fixtures()
    policies["policies"][0]["conflict_strategy"] = "source_wins"
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "reject or manual_review" in output

def test_rejects_raw_secret(tmp_path):
    registry, policies = fixtures()
    registry["providers"][0]["access_token"] = "never-store"
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "raw credentials are forbidden" in output

def test_rejects_url_in_host(tmp_path):
    registry, policies = fixtures()
    registry["providers"][0]["host"] = "https://gitlab.com/api"
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "hostname, not a URL" in output

def test_rejects_mutation_without_approval(tmp_path):
    registry, policies = fixtures()
    policies["policies"][0]["allow_mutation"] = True
    policies["policies"][0]["approval_required"] = False
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "approval_required must be true" in output

def test_rejects_non_string_capability_without_crashing(tmp_path):
    registry, policies = fixtures()
    registry["providers"][0]["capabilities"] = ["read", {"unexpected": "object"}]
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "invalid or duplicate capabilities" in output

def test_rejects_non_string_policy_id_without_crashing(tmp_path):
    registry, policies = fixtures()
    policies["policies"][0]["policy_id"] = {"unexpected": "object"}
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "policy_id is invalid" in output

def test_rejects_non_string_provider_reference_without_crashing(tmp_path):
    registry, policies = fixtures()
    policies["policies"][0]["provider_id"] = ["gitlab-mirror"]
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "provider_id is not registered" in output

def test_rejects_non_string_provider_type_without_crashing(tmp_path):
    registry, policies = fixtures()
    registry["providers"][0]["provider_type"] = {"unexpected": "object"}
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "provider_type is invalid" in output

def test_rejects_non_string_direction_without_crashing(tmp_path):
    registry, policies = fixtures()
    policies["policies"][0]["direction"] = ["to_vendor"]
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "direction is invalid" in output

def test_rejects_non_string_authority_without_crashing(tmp_path):
    registry, policies = fixtures()
    policies["policies"][0]["authority"] = {"unexpected": "object"}
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "authority must be explicit" in output

def test_rejects_non_string_conflict_strategy_without_crashing(tmp_path):
    registry, policies = fixtures()
    policies["policies"][0]["conflict_strategy"] = ["manual_review"]
    code, output = run(tmp_path, registry, policies)
    assert code == 1 and "conflict_strategy must be reject or manual_review" in output
