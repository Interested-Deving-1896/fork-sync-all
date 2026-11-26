"""Tests for the shared Origins provenance parser and validator."""
import importlib.util
from pathlib import Path

import pytest
import yaml

from origins import OriginsValidationError, load_manifest, normalize_manifest

ROOT = Path(__file__).resolve().parents[1]
VALID = {
    "influences": [{
        "source": "TraceMachina/nativelink",
        "url": "https://github.com/TraceMachina/nativelink",
        "relationship": "reference",
        "what": "Optional REAPI backend reference.",
        "artifact": "scripts/nativelink_adapter.py",
    }]
}


def test_repository_manifest_loads_and_normalizes():
    model = load_manifest(ROOT / "dep-graph/provenance.yml")
    assert any(item["source"] == "TraceMachina/nativelink" for item in model["influences"])
    assert model["influences"] == sorted(
        model["influences"], key=lambda item: item["source"].casefold()
    )


@pytest.mark.parametrize("payload, message", [
    ([], "root must be a mapping"),
    ({}, "missing required"),
    ({"influences": {}}, "must be a list"),
    ({"influences": ["bad"]}, "must be a mapping"),
    ({"influences": [{"source": "owner/repo"}]}, "url"),
    ({ "influences": [{**VALID["influences"][0], "relationship": "execute"}]}, "relationship"),
    ({ "influences": [{**VALID["influences"][0], "url": "http://github.com/TraceMachina/nativelink"}]}, "HTTPS"),
    ({ "influences": [{**VALID["influences"][0], "url": "https://github.com/other/repo"}]}, "same owner/repository"),
    ({ "influences": [{**VALID["influences"][0], "source": "TraceMachina/nativelink/extra"}]}, "owner/repository"),
    ({ "influences": [{**VALID["influences"][0], "extra": "unexpected"}]}, "unknown field"),
])
def test_invalid_manifests_fail_closed(payload, message):
    with pytest.raises(OriginsValidationError, match=message):
        normalize_manifest(payload)


def test_duplicate_sources_rejected_case_insensitively():
    entry = VALID["influences"][0]
    duplicate = {**entry, "source": "tracemachina/NATIVELINK"}
    with pytest.raises(OriginsValidationError, match="duplicates"):
        normalize_manifest({"influences": [entry, duplicate]})


def test_duplicate_yaml_keys_rejected(tmp_path):
    path = tmp_path / "duplicate.yml"
    path.write_text(
        "influences:\n"
        "  - source: owner/repo\n"
        "    source: other/repo\n"
        "    url: https://github.com/owner/repo\n"
        "    relationship: reference\n"
        "    what: test\n",
        encoding="utf-8",
    )
    with pytest.raises(OriginsValidationError, match="duplicate YAML mapping key"):
        load_manifest(path)


def test_normalization_does_not_mutate_input():
    import copy
    original = copy.deepcopy(VALID)
    normalize_manifest(original)
    assert original == VALID


def test_readme_origins_extract_only_exact_section_and_classify_hosts():
    from readme_origins import extract_readme_references

    markdown = """# Project
## Overview
https://github.com/ignored/not-an-origin
## Origins
- [External](https://github.com/Example/Source)
- duplicate https://github.com/example/source.
- [Internal](https://github.com/Interested-Deving-1896/engine)
- [KDE](https://invent.kde.org/frameworks/extra-cmake-modules)
- [GitLab](https://gitlab.com/group/subgroup/project)
- [GitLab tree URL](https://gitlab.com/group/subgroup/tree-project/-/tree/main)
- [GitLab project named issues](https://gitlab.com/group/subgroup/issues)
- [OSP GitLab](https://gitlab.com/openos-project/internal/project)
## Build
https://github.com/ignored/after-section
"""
    records = extract_readme_references(markdown)
    assert [(item["host"], item["slug"]) for item in records] == [
        ("github", "Example/Source"),
        ("gitlab", "group/subgroup/issues"),
        ("gitlab", "group/subgroup/project"),
        ("gitlab", "group/subgroup/tree-project"),
        ("gitlab", "openos-project/internal/project"),
        ("internal", "Interested-Deving-1896/engine"),
        ("kde", "frameworks/extra-cmake-modules"),
    ]


def test_readme_origins_external_only_preserves_sync_exclusions():
    from readme_origins import extract_readme_references

    markdown = """## Origins
https://github.com/Interested-Deving-1896/internal
https://gitlab.com/openos-project/private/nested/repo
https://gitlab.com/third-party/subgroup/project
"""
    records = extract_readme_references(markdown, external_only=True)
    assert [(item["host"], item["slug"]) for item in records] == [
        ("gitlab", "third-party/subgroup/project"),
    ]


def test_readme_origins_missing_section_is_empty():
    from readme_origins import extract_readme_references

    assert extract_readme_references("# No origins here\nhttps://github.com/a/b") == []


def test_readme_origins_cli_emits_tsv_for_shell_consumers():
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/readme_origins.py"), "--owner", "my-org"],
        input="## Origins\nhttps://github.com/example/project\nhttps://github.com/my-org/internal\n",
        text=True,
        capture_output=True,
        check=True,
        cwd=ROOT,
    )
    assert result.stdout.splitlines() == [
        "github|example/project|https://github.com/example/project",
        "internal|my-org/internal|https://github.com/my-org/internal",
    ]


def test_render_origins_cli_uses_shared_validation_and_rejects_duplicate_keys():
    import subprocess
    import sys

    script = str(ROOT / "scripts/render-origins.py")
    valid = """influences:
  - source: Example/project
    url: https://github.com/Example/project
    relationship: reference
    what: Example reference
"""
    result = subprocess.run(
        [sys.executable, script], input=valid, text=True,
        capture_output=True, cwd=ROOT,
    )
    assert result.returncode == 0
    assert "### Used as reference" in result.stdout
    assert "[Example/project](https://github.com/Example/project)" in result.stdout

    duplicate = """influences:
  - source: Example/project
    source: Example/shadow
    url: https://github.com/Example/project
    relationship: reference
    what: Example reference
"""
    rejected = subprocess.run(
        [sys.executable, script], input=duplicate, text=True,
        capture_output=True, cwd=ROOT,
    )
    assert rejected.returncode != 0
    assert "duplicate YAML mapping key" in rejected.stderr



def test_render_markdown_escapes_provenance_table_content():
    script = ROOT / "scripts/render-origins.py"
    spec = importlib.util.spec_from_file_location("render_origins", script)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    render_markdown = module.render_markdown

    model = normalize_manifest({
        "influences": [{
            "source": "Example/project",
            "url": "https://github.com/Example/project",
            "relationship": "reference",
            "what": "A | B\nsecond line",
            "artifact": "path/with`tick",
            "notes": "note | detail\ncontinued",
        }]
    })
    rendered = render_markdown(model)
    assert "| A \\| B second line (" in rendered
    assert "(``path/with`tick``)" in rendered
    assert "note \\| detail continued" in rendered



def test_readme_origins_nested_gitlab_ui_url_resolves_to_project_root():
    from readme_origins import extract_readme_references

    markdown = "\n".join([
        "## Origins",
        "https://gitlab.com/group/subgroup/project/-/tree/main",
        "",
    ])
    records = extract_readme_references(markdown)
    assert [(item["host"], item["slug"], item["url"]) for item in records] == [
        ("gitlab", "group/subgroup/project", "https://gitlab.com/group/subgroup/project")
    ]


def test_unhashable_yaml_mapping_keys_fail_with_validation_error(tmp_path):
    path = tmp_path / "unhashable-key.yml"
    path.write_text(
        "? [nested, key]\n"
        ": value\n"
        "influences: []\n",
        encoding="utf-8",
    )
    with pytest.raises(OriginsValidationError, match="scalar/hashable"):
        load_manifest(path)
