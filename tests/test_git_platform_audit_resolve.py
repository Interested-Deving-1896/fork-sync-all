"""Focused tests for the read-only Git platform audit evaluator."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("git_platform_audit", ROOT / "scripts" / "git-platform-audit-resolve.py")
assert SPEC and SPEC.loader
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


def manifest():
    return {
        "schema_version": 1,
        "source": {"platform": "github", "namespace": "source"},
        "mirrors": [{"platform": "github", "namespace": "mirror"}],
        "projects": [{"name": "alpha"}, {"name": "beta"}],
    }


def row(namespace, name):
    return {"platform": "github", "host": "https://github.com", "namespace": namespace, "name": name}


def snapshot(repositories, complete=True, fetched=1, expected=1):
    return {
        "schema_version": "1.0",
        "source_revision": "a" * 40,
        "observed_at": "2026-12-05T12:00:00Z",
        "pagination": {"complete": complete, "pages_fetched": fetched, "pages_expected": expected},
        "repositories": repositories,
    }


def test_complete_inventory_produces_exact_missing_and_unadmitted_targets():
    report = audit.evaluate(snapshot([row("source", "alpha"), row("mirror", "alpha")]), manifest())
    assert report["coverage"]["complete"] is True
    missing = [f for f in report["findings"] if f["code"] == "repository_missing"]
    assert {f["target"]["namespace"] + "/" + f["target"]["name"] for f in missing} == {
        "source/beta", "mirror/beta"
    }
    assert all(p["authorization_required"] and not p["execution_enabled"] for p in report["remediation_plan"])


def test_incomplete_pagination_never_claims_repository_missing():
    report = audit.evaluate(snapshot([], complete=False, fetched=1, expected=2), manifest())
    assert any(f["code"] == "inventory_incomplete" for f in report["findings"])
    assert not any(f["code"] == "repository_missing" for f in report["findings"])


def test_duplicate_identity_is_ambiguous():
    report = audit.evaluate(snapshot([row("source", "alpha"), row("source", "alpha")]), manifest())
    assert any(f["code"] == "duplicate_repository_identity" and f["classification"] == "ambiguous"
               for f in report["findings"])


def test_unadmitted_repository_is_candidate_not_auto_admitted():
    report = audit.evaluate(snapshot([row("source", "alpha"), row("mirror", "alpha"), row("other", "new")]), manifest())
    finding = next(f for f in report["findings"] if f["code"] == "repository_not_admitted")
    assert finding["target"]["namespace"] == "other"
    assert any(p["operation"] == "admission.review" for p in report["remediation_plan"])


def test_credential_health_uses_reference_only_and_never_rotation():
    data = snapshot([row("source", "alpha"), row("source", "beta"),
                     row("mirror", "alpha"), row("mirror", "beta")])
    data["credential_health"] = [{
        "credential_ref": "secret://github/sync-token",
        "status": "unhealthy",
        "checked_at": "2026-12-05T12:00:00Z",
    }]
    report = audit.evaluate(data, manifest())
    assert any(f["code"] == "credential_health_unhealthy" for f in report["findings"])
    assert all(p["operation"] != "credential.rotate" for p in report["remediation_plan"])
    assert report["policy"]["secret_values_consumed"] is False


def test_malformed_pagination_fails_closed():
    data = snapshot([])
    data["pagination"]["complete"] = True
    data["pagination"]["pages_fetched"] = 0
    data["pagination"]["pages_expected"] = 1
    try:
        audit.evaluate(data, manifest())
    except audit.AuditError as exc:
        assert "cannot be complete" in str(exc)
    else:
        raise AssertionError("inconsistent pagination must fail closed")


def test_identity_rejects_userinfo_and_non_https_hosts():
    try:
        audit.identity(row("source", "alpha") | {"host": "https://user:pass@github.com"})
    except audit.AuditError:
        pass
    else:
        raise AssertionError("credential-bearing host must be rejected")


def test_credential_ref_rejects_secret_material_without_echoing_it():
    secret_like_values = [
        "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
        "Bearer abcdefghijklmnopqrstuvwxyz012345",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.signature",
        "-----BEGIN PRIVATE KEY-----",
        "ref:valid?token=ghp_abcdefghijklmnopqrstuvwxyz",
        "https://user:password@example.invalid/secret",
        "ref:ghp_abcdefghijklmnopqrstuvwxyz0123456789",
        "secret://tokens/github_pat_abcdefghijklmnopqrstuvwxyz0123456789",
        "ref:Bearer abcdefghijklmnopqrstuvwxyz012345",
        "secret://jwt/eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.signature",
        "ref:-----BEGIN PRIVATE KEY-----",
    ]
    for value in secret_like_values:
        data = snapshot([row("source", "alpha"), row("source", "beta"),
                         row("mirror", "alpha"), row("mirror", "beta")])
        data["credential_health"] = [{
            "credential_ref": value,
            "status": "unhealthy",
            "checked_at": "2026-12-05T12:00:00Z",
        }]
        try:
            audit.evaluate(data, manifest())
        except audit.AuditError as exc:
            assert value not in str(exc)
        else:
            raise AssertionError("secret-shaped credential reference must be rejected")
