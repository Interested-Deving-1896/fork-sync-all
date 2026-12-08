import importlib.util, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("fsa_semver_policy",ROOT/"scripts"/"semver_policy.py")
POLICY=importlib.util.module_from_spec(SPEC); sys.modules[SPEC.name]=POLICY; SPEC.loader.exec_module(POLICY)
def test_valid_tag_requires_explicit_prefix_and_never_authorizes():
    r=POLICY.evaluate({"schema_version":1,"context":"tag","version":"v1.2.3","tag_prefix":"v"})
    assert r["decision"]=="version_valid" and r["normalized_version"]=="1.2.3"
    assert r["authorization"]=="not_evaluated" and r["artifact_integrity"]=="not_evaluated"
def test_constraint_match_is_not_authorization():
    r=POLICY.evaluate({"schema_version":1,"context":"ota","version":"1.5.0","constraint":"^1.0.0"})
    assert r["decision"]=="constraint_match" and r["constraint_result"]=="match"
    assert r["authorization"]=="not_evaluated"
def test_constraint_mismatch_is_separate():
    r=POLICY.evaluate({"schema_version":1,"context":"release","version":"2.0.0","constraint":"<2.0.0"})
    assert r["decision"]=="constraint_mismatch" and r["authorization"]=="not_evaluated"
def test_prefix_is_never_implicit():
    try: POLICY.evaluate({"schema_version":1,"context":"tag","version":"v1.2.3"})
    except POLICY.SEMVER.SemVerError: return
    raise AssertionError("implicit v-prefix stripping must not occur")
def test_prefix_is_context_bound_and_exact():
    requests=[
      {"schema_version":1,"context":"release","version":"v1.2.3","tag_prefix":"v"},
      {"schema_version":1,"context":"tag","version":"x1.2.3","tag_prefix":"v"},
      {"schema_version":1,"context":"unknown","version":"1.2.3"}]
    for req in requests:
      try: POLICY.evaluate(req)
      except POLICY.SEMVER.SemVerError: continue
      raise AssertionError(f"request should fail closed: {req}")
def test_embedded_and_vendor_uaapi_copies_match():
    a=ROOT/"fsa-api"/"uaa"/"lib"/"semver.py"; b=ROOT/"vendor"/"unified-agnostic-api"/"lib"/"semver.py"
    assert a.read_bytes()==b.read_bytes()
