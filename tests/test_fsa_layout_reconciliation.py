"""Tests for the read-only FSA layout reconciliation planner."""

import importlib.util
import json
import subprocess
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "fsa_layout_reconciliation",
    Path(__file__).parents[1] / "scripts" / "fsa-layout-reconciliation.py",
)
PLANNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PLANNER)


def test_managed_plan_only_proposes_explicit_owned_move(tmp_path):
    (tmp_path / "legacy").mkdir()
    (tmp_path / "legacy" / "a.txt").write_text("data", encoding="utf-8")
    mappings = [{"source": "legacy/a.txt", "destination": "docs/a.txt", "ownership": "fsa_managed", "relationships": ["fsa_managed"]}]
    plan = PLANNER.build_plan(tmp_path, "fsa_managed", mappings)
    assert plan["proposals"][0]["status"] == "move_candidate"
    assert plan["safety"]["writes_performed"] is False
    assert (tmp_path / "legacy" / "a.txt").exists()


def test_collision_is_reported_without_overwrite(tmp_path):
    (tmp_path / "old").mkdir()
    (tmp_path / "new").mkdir()
    (tmp_path / "old" / "file").write_text("old", encoding="utf-8")
    (tmp_path / "new" / "file").write_text("new", encoding="utf-8")
    mapping = [{"source": "old/file", "destination": "new/file", "ownership": "fsa_managed", "relationships": ["fsa_managed"]}]
    plan = PLANNER.build_plan(tmp_path, "fsa_managed", mapping)
    assert plan["proposals"][0]["status"] == "collision"
    assert (tmp_path / "new" / "file").read_text(encoding="utf-8") == "new"


def test_imported_and_mirrored_relationships_are_inspection_only(tmp_path):
    (tmp_path / "legacy").mkdir()
    (tmp_path / "legacy" / "a").write_text("x", encoding="utf-8")
    mapping = [{"source": "legacy/a", "destination": "new/a", "ownership": "fsa_managed", "relationships": ["fsa_imported", "fsa_mirrored"]}]
    for relationship in ("fsa_imported", "fsa_mirrored"):
        plan = PLANNER.build_plan(tmp_path, relationship, mapping)
        assert plan["proposals"][0]["status"] == "inspection_only"


def test_direct_api_enforces_relationship_scope(tmp_path):
    (tmp_path / "source").write_text("x", encoding="utf-8")
    out_of_scope = [{
        "source": "source",
        "destination": "new/source",
        "ownership": "fsa_managed",
        "relationships": ["fsa_imported"],
    }]
    plan = PLANNER.build_plan(tmp_path, "fsa_managed", out_of_scope)
    assert plan["mapping_count"] == 0
    assert plan["proposals"] == []

    invalid_scope = [{
        "source": "source",
        "destination": "new/source",
        "ownership": "fsa_managed",
        "relationships": [],
    }]
    try:
        PLANNER.build_plan(tmp_path, "fsa_managed", invalid_scope)
    except ValueError as exc:
        assert "invalid relationships" in str(exc)
    else:
        raise AssertionError("empty relationship scope must be rejected")


def test_template_consumer_requires_fsa_template_ownership(tmp_path):
    (tmp_path / "legacy").mkdir()
    (tmp_path / "legacy" / "a").write_text("x", encoding="utf-8")
    mappings = [
        {"source": "legacy/a", "destination": "new/a", "ownership": "consumer", "relationships": ["fsa_template_consumer"]},
        {"source": "legacy/a", "destination": "new/b", "ownership": "fsa_template", "relationships": ["fsa_template_consumer"]},
    ]
    plan = PLANNER.build_plan(tmp_path, "fsa_template_consumer", mappings)
    assert [item["destination"] for item in plan["proposals"]] == ["new/b"]


def test_inventory_is_deterministic_and_excludes_git_metadata(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "secret").write_text("ignored", encoding="utf-8")
    (tmp_path / "b").write_text("2", encoding="utf-8")
    (tmp_path / "a").write_text("1", encoding="utf-8")
    first = PLANNER.inventory(tmp_path)
    second = PLANNER.inventory(tmp_path)
    assert first == second
    assert [item["path"] for item in first] == ["a", "b"]


def test_safe_relative_rejects_noncanonical_dot_and_empty_segments():
    for value in (".", "a/.", "a//b", "a/", "a/../b", "../a", "C:/outside"):
        try:
            PLANNER.safe_relative(value, "test path")
        except ValueError:
            pass
        else:
            raise AssertionError(f"noncanonical path must be rejected: {value}")


def test_mapping_file_rejects_path_traversal(tmp_path):
    path = tmp_path / "mapping.json"
    path.write_text(json.dumps({
        "schema_version": "1.0",
        "mappings": [{
            "source": "../outside",
            "destination": "inside",
            "relationships": ["fsa_managed"],
            "ownership": "fsa_managed",
        }],
    }), encoding="utf-8")
    try:
        PLANNER.load_mappings(path, "fsa_managed")
    except ValueError as exc:
        assert "inside the repository" in str(exc)
    else:
        raise AssertionError("path traversal must be rejected")


def test_symlinked_directory_is_inventoried_without_traversal(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    (target / "inside").write_text("do not traverse", encoding="utf-8")
    link = tmp_path / "linked"
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        return
    records = PLANNER.inventory(tmp_path)
    by_path = {item["path"]: item for item in records}
    assert by_path["linked"]["kind"] == "symlink"
    assert "linked/inside" not in by_path


def test_read_only_relationship_still_reports_destination_collision(tmp_path):
    (tmp_path / "source").write_text("upstream", encoding="utf-8")
    (tmp_path / "destination").write_text("local", encoding="utf-8")
    mapping = [{
        "source": "source",
        "destination": "destination",
        "ownership": "fsa_managed",
        "relationships": ["fsa_imported", "fsa_mirrored"],
    }]
    for relationship in ("fsa_imported", "fsa_mirrored"):
        plan = PLANNER.build_plan(tmp_path, relationship, mapping)
        assert plan["proposals"][0]["status"] == "collision"
        assert plan["proposals"][0]["mutation_permitted_by_planner"] is False


def test_checked_in_layout_contract_is_valid_yaml_with_vendor_identity():
    import yaml

    contract_path = Path(__file__).parents[1] / "config" / "fsa-layout.yml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    assert contract["layout_id"] == "fsa.repository"
    assert contract["vendor_identity"]["vendor_id"] == "fsa.vendor.fork-sync-all"
    assert contract["vendor_identity"]["permanent"] is True
    assert contract["vendor_identity"]["relationship_types"] == [
        "fsa_managed",
        "fsa_mirrored",
        "fsa_imported",
        "fsa_template_consumer",
    ]


def test_plan_records_verified_base_git_objects_and_inventory_digest(tmp_path):
    (tmp_path / "tracked").write_text("content", encoding="utf-8")
    plan = PLANNER.build_plan(tmp_path, "fsa_managed", [])
    assert plan["base"] is None
    assert len(plan["inventory_digest_sha256"]) == 64


def test_plan_rejects_incomplete_or_malformed_base_git_identity(tmp_path):
    for kwargs in (
        {"base_commit": "a" * 40},
        {"base_commit": "not-a-sha", "base_tree": "b" * 40},
    ):
        try:
            PLANNER.build_plan(tmp_path, "fsa_managed", [], **kwargs)
        except ValueError as exc:
            assert "base_" in str(exc)
        else:
            raise AssertionError("invalid base Git identity must be rejected")


def test_git_bound_plan_rejects_dirty_or_untracked_checkout(tmp_path):
    (tmp_path / "tracked.txt").write_text("initial", encoding="utf-8")
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "FSA tests"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "fsa-tests@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "tracked.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-m", "fixture"], check=True, capture_output=True)
    commit = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    tree = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD^{tree}"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()

    (tmp_path / "tracked.txt").write_text("modified", encoding="utf-8")
    try:
        PLANNER.build_plan(tmp_path, "fsa_managed", [], base_commit=commit, base_tree=tree)
    except ValueError as exc:
        assert "working tree must be clean" in str(exc)
    else:
        raise AssertionError("tracked modifications must invalidate a Git-bound plan")

    (tmp_path / "tracked.txt").write_text("initial", encoding="utf-8")
    (tmp_path / "untracked.txt").write_text("untracked", encoding="utf-8")
    try:
        PLANNER.build_plan(tmp_path, "fsa_managed", [], base_commit=commit, base_tree=tree)
    except ValueError as exc:
        assert "working tree must be clean" in str(exc)
    else:
        raise AssertionError("untracked files must invalidate a Git-bound plan")


def test_git_bound_plan_requires_checked_out_commit(tmp_path):
    (tmp_path / "tracked.txt").write_text("one", encoding="utf-8")
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "FSA tests"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "fsa-tests@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "tracked.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-m", "first"], check=True, capture_output=True)
    old_commit = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    old_tree = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD^{tree}"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    (tmp_path / "tracked.txt").write_text("two", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "tracked.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-m", "second"], check=True, capture_output=True)
    try:
        PLANNER.build_plan(tmp_path, "fsa_managed", [], base_commit=old_commit, base_tree=old_tree)
    except ValueError as exc:
        assert "must match the checked-out HEAD" in str(exc)
    else:
        raise AssertionError("base commit must match the checked-out HEAD")


def test_git_bound_plan_records_blob_identity_and_validates_tree(tmp_path):
    (tmp_path / "tracked.txt").write_text("tracked content", encoding="utf-8")
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "FSA tests"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "fsa-tests@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "tracked.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-m", "fixture"], check=True, capture_output=True)
    commit = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    tree = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD^{tree}"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    blob = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD:tracked.txt"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()

    plan = PLANNER.build_plan(
        tmp_path, "fsa_managed", [], base_commit=commit, base_tree=tree
    )
    tracked = next(item for item in plan["inventory"] if item["path"] == "tracked.txt")
    assert tracked["git_object_sha"] == blob
    assert tracked["git_object_type"] == "blob"
    assert tracked["git_mode"] == "100644"

    try:
        PLANNER.build_plan(
            tmp_path, "fsa_managed", [], base_commit=commit, base_tree="0" * 40
        )
    except ValueError as exc:
        assert "does not match" in str(exc)
    else:
        raise AssertionError("mismatched base tree must be rejected")


def test_inventory_identifies_lfs_pointers_and_casefold_collisions(tmp_path):
    (tmp_path / "pointer.dat").write_text(
        "version https://git-lfs.github.com/spec/v1\\n"
        "oid sha256:" + "a" * 64 + "\\nsize 123\\n",
        encoding="utf-8",
    )
    (tmp_path / "Readme").write_text("upper", encoding="utf-8")
    (tmp_path / "README").write_text("lower", encoding="utf-8")
    plan = PLANNER.build_plan(tmp_path, "fsa_managed", [])
    pointer = next(item for item in plan["inventory"] if item["path"] == "pointer.dat")
    assert pointer["git_lfs_pointer"] is True
    assert plan["summary"]["casefold_path_collisions"] == 1
    assert plan["path_collisions"] == [["README", "Readme"]]


def test_git_submodule_is_inventoried_as_gitlink_without_traversal(tmp_path):
    root = tmp_path / "main"
    subrepo = tmp_path / "sub"
    root.mkdir()
    subrepo.mkdir()
    for repo_path in (root, subrepo):
        subprocess.run(["git", "init", str(repo_path)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo_path), "config", "user.name", "FSA tests"], check=True)
        subprocess.run(["git", "-C", str(repo_path), "config", "user.email", "fsa-tests@example.invalid"], check=True)
    (subrepo / "nested.txt").write_text("submodule", encoding="utf-8")
    subprocess.run(["git", "-C", str(subrepo), "add", "nested.txt"], check=True)
    subprocess.run(["git", "-C", str(subrepo), "commit", "-m", "submodule fixture"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(root), "-c", "protocol.file.allow=always", "submodule", "add", str(subrepo), "vendor/sub"],
        check=True, capture_output=True,
    )
    subprocess.run(["git", "-C", str(root), "commit", "-am", "add submodule"], check=True, capture_output=True)
    commit = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()
    tree = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD^{tree}"], check=True, capture_output=True, text=True
    ).stdout.strip()
    plan = PLANNER.build_plan(root, "fsa_managed", [], base_commit=commit, base_tree=tree)
    submodule = next(item for item in plan["inventory"] if item["path"] == "vendor/sub")
    assert submodule["kind"] == "submodule"
    assert submodule["git_mode"] == "160000"
    assert submodule["git_object_type"] == "commit"
    assert "vendor/sub/nested.txt" not in {item["path"] for item in plan["inventory"]}
