import copy, json
from pathlib import Path
import pytest
from fsa_engines.agnostic_git_repository_settings import ContractError, digest, evaluate, plan, validate, verify

FIXTURES=Path(__file__).parent/"fixtures"/"agnostic-git-repository-settings"/"cases.json"
def case(provider="github"):
    return json.loads(FIXTURES.read_text())[provider]
def test_github_drift_plan_is_deterministic_and_non_executable():
    x=case(); findings=evaluate(x["desired"],x["observation"],x["capabilities"],evaluated_at="2026-12-20T12:00:00Z")
    assert [(f["setting_id"],f["classification"]) for f in findings]==[("allow_squash_merge","drifted"),("topics","compliant")]
    proposal=plan(x["desired"],x["observation"],x["capabilities"],findings)
    assert proposal["execution_authorized"] is False and proposal["mode"]=="plan_only"
    assert len(proposal["actions"])==1 and proposal["actions"][0]["setting_id"]=="allow_squash_merge"
    assert proposal["plan_digest"]==digest({k:v for k,v in proposal.items() if k!="plan_digest"})
    assert proposal==plan(x["desired"],x["observation"],x["capabilities"],findings)
@pytest.mark.parametrize("state,expected",[("inaccessible","inaccessible"),("inherited","inherited"),("write_only","unknown"),("unsupported","unsupported"),("conflicting","conflicting"),("unknown","unknown")])
def test_unsafe_or_ambiguous_states_fail_closed(state,expected):
    x=case(); x["observation"]["settings"]["allow_squash_merge"]["state"]=state
    assert evaluate(x["desired"],x["observation"],x["capabilities"],evaluated_at="2026-12-20T12:00:00Z")[0]["classification"]==expected
def test_stale_partial_and_missing_observations_never_pass():
    x=case(); old=copy.deepcopy(x["observation"]); old["observed_at"]="2026-12-18T12:00:00Z"
    assert evaluate(x["desired"],old,x["capabilities"],evaluated_at="2026-12-20T12:00:00Z")[0]["classification"]=="stale"
    partial=copy.deepcopy(x["observation"]); partial["pagination_complete"]=False
    assert evaluate(x["desired"],partial,x["capabilities"],evaluated_at="2026-12-20T12:00:00Z")[0]["classification"]=="unknown"
    missing=copy.deepcopy(x["observation"]); missing["settings"].pop("allow_squash_merge")
    assert evaluate(x["desired"],missing,x["capabilities"],evaluated_at="2026-12-20T12:00:00Z")[0]["classification"]=="unknown"
def test_exact_provider_and_immutable_target_identity_are_mandatory():
    x=case(); x["observation"]["target"]["immutable_id"]="repo:elsewhere"
    with pytest.raises(ContractError): evaluate(x["desired"],x["observation"],x["capabilities"],evaluated_at="2026-12-20T12:00:00Z")
def test_malformed_contract_version_and_shapes_rejected():
    x=case(); bad=copy.deepcopy(x["desired"]); bad["contract_version"]="0.9.0"
    with pytest.raises(ContractError): validate("desired_state",bad)
    bad=copy.deepcopy(x["observation"]); bad["complete"]="yes"
    with pytest.raises(ContractError): validate("observation",bad)
def test_gitlab_native_semantics_not_assumed_equivalent():
    x=case("gitlab"); findings=evaluate(x["desired"],x["observation"],x["capabilities"],evaluated_at="2026-12-20T12:00:00Z")
    assert {f["classification"] for f in findings}=={"compliant","unsupported"}
def test_write_only_capability_is_unknown_and_never_planned():
    x=case(); x["desired"]["settings"]["secret_setting"]={"state":"value","value":True}
    x["capabilities"]["settings"]["secret_setting"]={"supported":True,"access":"write_only","scope":"repository","operation":"set_secret_setting"}
    x["observation"]["settings"]["secret_setting"]={"state":"write_only"}
    fs=evaluate(x["desired"],x["observation"],x["capabilities"],evaluated_at="2026-12-20T12:00:00Z")
    assert next(f for f in fs if f["setting_id"]=="secret_setting")["classification"]=="unknown"
    assert all(a["setting_id"]!="secret_setting" for a in plan(x["desired"],x["observation"],x["capabilities"],fs)["actions"])
def test_readback_verification_requires_exact_target():
    x=case(); fs=evaluate(x["desired"],x["observation"],x["capabilities"],evaluated_at="2026-12-20T12:00:00Z")
    proposal=plan(x["desired"],x["observation"],x["capabilities"],fs); post=copy.deepcopy(x["observation"])
    post["settings"]["allow_squash_merge"]={"state":"observed","value":False}
    checked=verify(proposal,post,verified_at="2026-12-20T12:01:00Z")
    assert checked["status"]=="verified" and checked["independent_readback"] is False
    post["target"]["immutable_id"]="repo:other"
    with pytest.raises(ContractError): verify(proposal,post,verified_at="2026-12-20T12:01:00Z")
def test_package_exposes_no_writer_or_transport_api():
    import fsa_engines.agnostic_git_repository_settings as module
    assert not ({"apply","dispatch","request","client","execute","write_settings"} & set(dir(module)))

def test_repository_settings_catalog_is_typed_and_rejects_invalid_mutability():
    document={"contract_version":"1.0.0","target":{"provider":"github","host":"https://api.github.com","namespace":"org","immutable_id":"repo:123","canonical_path":"org/example"},
              "settings":{"issues_enabled":{"value_type":"boolean","scope":"repository","mutability":"read_write","provider_native_key":"has_issues","constraints":{},"extensions":{"github":{"api_field":"has_issues"}}}}}
    assert validate("repository_settings",document)==document
    invalid=copy.deepcopy(document)
    invalid["settings"]["issues_enabled"]["mutability"]="sometimes"
    with pytest.raises(ContractError): validate("repository_settings",invalid)

def test_planner_rejects_findings_from_different_inputs_and_does_not_trust_forged_drift():
    x=case(); findings=evaluate(x["desired"],x["observation"],x["capabilities"],evaluated_at="2026-12-20T12:00:00Z")
    tampered=copy.deepcopy(findings); tampered[0]["evidence"]["observation_digest"]="0"*64
    with pytest.raises(ContractError): plan(x["desired"],x["observation"],x["capabilities"],tampered)
    # Even a forged drift classification cannot create a no-op write proposal.
    x["desired"]["settings"]["allow_squash_merge"]["value"]=True
    forged=copy.deepcopy(findings)
    forged[0]["desired"]=x["desired"]["settings"]["allow_squash_merge"]
    forged[0]["finding_id"]=__import__("fsa_engines.agnostic_git_repository_settings",fromlist=["digest"]).digest({"target":forged[0]["target"],"setting_id":forged[0]["setting_id"],"desired":forged[0]["desired"],"observed":forged[0]["observed"],"classification":forged[0]["classification"]})
    forged[0]["evidence"]["desired_digest"]=__import__("fsa_engines.agnostic_git_repository_settings",fromlist=["digest"]).digest(x["desired"])
    assert plan(x["desired"],x["observation"],x["capabilities"],forged)["actions"]==[]
def test_verification_rejects_stale_readback_as_unknown():
    x=case(); findings=evaluate(x["desired"],x["observation"],x["capabilities"],evaluated_at="2026-12-20T12:00:00Z")
    proposal=plan(x["desired"],x["observation"],x["capabilities"],findings)
    stale=copy.deepcopy(x["observation"]); stale["observed_at"]="2026-12-20T10:00:00Z"
    result=verify(proposal,stale,verified_at="2026-12-20T12:01:00Z")
    assert result["status"]=="unknown"

def test_schema_pack_defines_all_seven_contract_documents():
    schema_path=Path(__file__).parents[1]/"schemas"/"agnostic-git-repository-settings"/"v1"/"contracts.schema.json"
    schema=json.loads(schema_path.read_text(encoding="utf-8"))
    expected={"repository_settings","provider_capabilities","observation","desired_state","drift_finding","remediation_plan","verification_result"}
    assert expected.issubset(set(schema["$defs"]))
    refs={entry["$ref"].rsplit("/",1)[-1] for entry in schema["oneOf"]}
    assert expected.issubset(refs)
def test_reference_module_has_no_network_or_mutation_imports():
    import ast
    source=(Path(__file__).parents[1]/"fsa_engines"/"agnostic_git_repository_settings.py").read_text(encoding="utf-8")
    tree=ast.parse(source)
    forbidden={"requests","httpx","urllib","socket","subprocess","aiohttp","boto3"}
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):
            assert not any(alias.name.split(".")[0] in forbidden for alias in node.names)
        elif isinstance(node,ast.ImportFrom):
            assert (node.module or "").split(".")[0] not in forbidden
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            assert node.name not in {"apply","dispatch","execute","write_settings","update_settings","delete_settings"}
