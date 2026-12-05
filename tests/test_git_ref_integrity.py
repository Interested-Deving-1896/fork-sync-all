import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "git_ref_integrity", Path(__file__).resolve().parents[1] / "scripts" / "git-ref-integrity.py"
)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)

A = "a" * 40
B = "b" * 40


def document(observed_id=A):
    return {
        "schema_version": "1.0",
        "comparison_subject": "registered-import:project-x",
        "canonical": {"provider": "gitlab", "repository": "group/project-x", "refs": [
            {"name": "refs/heads/main", "object_id": A, "object_type": "commit"},
            {"name": "refs/tags/v1", "object_id": B, "object_type": "tag", "peeled_object_id": A},
        ]},
        "observed": {"provider": "github", "repository": "owner/project-x", "refs": [
            {"name": "refs/tags/v1", "object_id": B, "object_type": "tag", "peeled_object_id": A},
            {"name": "refs/heads/main", "object_id": observed_id, "object_type": "commit"},
        ]},
    }


def test_identical_ref_maps_have_matching_typed_digests():
    report = module.compare_ref_maps(document())
    assert report["status"] == "matched"
    assert report["canonical"]["digest"]["algorithm"] == "sha-256"
    assert report["canonical"]["digest"]["scope"] == "manifest"
    assert report["canonical"]["digest"]["value"] == report["observed"]["digest"]["value"]
    assert report["execution_enabled"] is False
    assert report["network_accessed"] is False


def test_ref_mismatch_is_needs_review():
    report = module.compare_ref_maps(document(B))
    assert report["status"] == "needs_review"
    assert report["ref_differences"]["object_id_mismatches"][0]["name"] == "refs/heads/main"


def test_duplicate_refs_rejected():
    data = document()
    data["canonical"]["refs"].append(data["canonical"]["refs"][0])
    try:
        module.compare_ref_maps(data)
    except module.RefIntegrityError:
        pass
    else:
        raise AssertionError("duplicate refs must be rejected")


def test_unexpected_or_credential_fields_rejected():
    data = document()
    data["canonical"]["token"] = "not-allowed"
    try:
        module.compare_ref_maps(data)
    except module.RefIntegrityError:
        pass
    else:
        raise AssertionError("unexpected fields must be rejected")


def test_unsafe_ref_name_rejected():
    data = document()
    data["canonical"]["refs"][0]["name"] = "refs/heads/../main"
    try:
        module.compare_ref_maps(data)
    except module.RefIntegrityError:
        pass
    else:
        raise AssertionError("unsafe ref names must be rejected")


def test_repository_identity_rejects_url_or_credential_material():
    data = document()
    data["canonical"]["repository"] = "owner/repo?token=secret"
    try:
        module.compare_ref_maps(data)
    except module.RefIntegrityError:
        pass
    else:
        raise AssertionError("URL/query material must be rejected")


def test_malformed_object_type_fails_closed():
    data = document()
    data["canonical"]["refs"][0]["object_type"] = []
    try:
        module.compare_ref_maps(data)
    except module.RefIntegrityError:
        pass
    else:
        raise AssertionError("malformed object type must be rejected")


def test_dotdot_ref_component_rejected():
    data = document()
    data["canonical"]["refs"][0]["name"] = "refs/heads/release..next"
    try:
        module.compare_ref_maps(data)
    except module.RefIntegrityError:
        pass
    else:
        raise AssertionError("dot-dot ref name must be rejected")
