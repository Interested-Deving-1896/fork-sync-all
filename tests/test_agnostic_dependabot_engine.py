"""Offline tests for the read-only Agnostic Dependabot planner."""

import copy

import pytest

from agnostic_dependabot_engine import InputError, build_plan


REVISION = "a" * 40


def dependency(**overrides):
    item = {
        "id": "pypi:requests",
        "ecosystem": "pypi",
        "name": "requests",
        "current_version": "2.31.0",
        "latest_version": "2.31.1",
        "direct": True,
        "scope": "runtime",
        "observation_status": "ready",
        "security_advisories": [],
    }
    item.update(overrides)
    return item


def inventory(*dependencies):
    return {
        "schema_version": 1,
        "provider": "github",
        "source_revision": REVISION,
        "dependencies": list(dependencies),
    }


def test_patch_plan_is_deterministic_and_read_only():
    first = build_plan(inventory(dependency()))
    second = build_plan(inventory(dependency()))
    assert first == second
    assert first["results"][0]["status"] == "proposed"
    assert first["results"][0]["update_class"] == "patch"
    assert first["execution"] == {
        "mode": "offline_plan_only",
        "provider_mutations": False,
        "dependabot_core_invoked": False,
        "pull_requests_created": False,
    }


def test_input_order_does_not_change_plan_digest():
    a = dependency()
    b = dependency(id="pypi:urllib3", name="urllib3")
    assert build_plan(inventory(a, b))["plan_sha256"] == build_plan(inventory(b, a))["plan_sha256"]


@pytest.mark.parametrize(
    ("latest", "maximum", "expected"),
    [
        ("2.31.2", "patch", "proposed"),
        ("2.32.0", "patch", "blocked"),
        ("3.0.0", "minor", "blocked"),
        ("2.32.0", "minor", "proposed"),
        ("2.31.0", "major", "current"),
        ("2.30.9", "major", "blocked"),
    ],
)
def test_routine_update_policy(latest, maximum, expected):
    result = build_plan(inventory(dependency(latest_version=latest)), {"max_routine_update": maximum})
    assert result["results"][0]["status"] == expected


def test_security_remediation_is_separate_from_routine_policy():
    item = dependency(
        latest_version="2.99.0",
        security_advisories=[{
            "id": "GHSA-example",
            "severity": "high",
            "fixed_version": "2.31.2",
        }],
    )
    result = build_plan(inventory(item), {"max_routine_update": "none"})
    assert result["results"][0]["status"] == "proposed"
    assert result["results"][0]["update_class"] == "security"
    assert result["results"][0]["target_version"] == "2.31.2"


def test_security_remediation_does_not_require_routine_latest_version():
    item = dependency(
        latest_version=None,
        security_advisories=[{
            "id": "GHSA-fixed",
            "severity": "high",
            "fixed_version": "2.31.2",
        }],
    )
    result = build_plan(inventory(item))
    assert result["results"][0]["status"] == "proposed"
    assert result["results"][0]["update_class"] == "security"
    assert result["results"][0]["target_version"] == "2.31.2"


def test_security_updates_can_be_disabled_by_policy():
    item = dependency(security_advisories=[{
        "id": "GHSA-example", "severity": "critical", "fixed_version": "2.31.2"
    }])
    result = build_plan(inventory(item), {"allow_security_updates": False})
    assert result["results"][0]["reason"] == "security_updates_disabled"


@pytest.mark.parametrize(
    ("state", "expected", "reason"),
    [
        ("unsupported", "unsupported", "observation_unsupported"),
        ("not_applicable", "unsupported", "observation_not_applicable"),
        ("inaccessible", "blocked", "observation_inaccessible"),
        ("stale", "blocked", "observation_stale"),
        ("unknown", "blocked", "observation_unknown"),
    ],
)
def test_incomplete_observations_fail_closed(state, expected, reason):
    result = build_plan(inventory(dependency(observation_status=state)))
    assert result["results"][0]["status"] == expected
    assert result["results"][0]["reason"] == reason


def test_ecosystem_allowlist_and_ignore_rules():
    result = build_plan(
        inventory(dependency(), dependency(id="npm:lodash", ecosystem="npm", name="lodash")),
        {"allow_ecosystems": ["pypi"], "ignore_ids": ["pypi:requests"]},
    )
    by_id = {item["dependency_id"]: item for item in result["results"]}
    assert by_id["pypi:requests"]["status"] == "ignored"
    assert by_id["npm:lodash"]["status"] == "unsupported"


def test_duplicate_ids_are_rejected():
    with pytest.raises(InputError, match="duplicate dependency id"):
        build_plan(inventory(dependency(), dependency()))


def test_unpinned_or_non_semver_versions_fail_closed():
    with pytest.raises(InputError, match="stable semantic version"):
        build_plan(inventory(dependency(current_version="latest")))


def test_invalid_revision_is_rejected():
    bad = inventory(dependency())
    bad["source_revision"] = "main"
    with pytest.raises(InputError, match="commit digest"):
        build_plan(bad)


def test_missing_latest_version_is_blocked_without_inference():
    result = build_plan(inventory(dependency(latest_version=None)))
    assert result["results"][0]["status"] == "blocked"
    assert result["results"][0]["reason"] == "latest_version_missing"


def test_plan_digest_changes_when_policy_changes():
    inventory_doc = inventory(dependency())
    patch = build_plan(inventory_doc, {"max_routine_update": "patch"})
    major = build_plan(inventory_doc, {"max_routine_update": "major"})
    assert patch["plan_sha256"] != major["plan_sha256"]


def test_input_documents_are_not_mutated():
    doc = inventory(dependency())
    before = copy.deepcopy(doc)
    build_plan(doc)
    assert doc == before

def test_unknown_security_severity_fails_closed():
    item = dependency(security_advisories=[{
        "id": "GHSA-unknown", "severity": "unknown", "fixed_version": "2.31.2"
    }])
    result = build_plan(inventory(item))
    assert result["results"][0]["status"] == "blocked"
    assert result["results"][0]["reason"] == "security_severity_unknown"


def test_all_security_advisories_must_have_a_fix_version():
    item = dependency(security_advisories=[
        {"id": "GHSA-fixed", "severity": "high", "fixed_version": "2.31.2"},
        {"id": "GHSA-unfixed", "severity": "moderate"},
    ])
    result = build_plan(inventory(item))
    assert result["results"][0]["status"] == "blocked"
    assert result["results"][0]["reason"] == "security_fix_version_unavailable"
