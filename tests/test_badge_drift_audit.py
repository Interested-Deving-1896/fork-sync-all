import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "badge_drift_audit.py"
SPEC = importlib.util.spec_from_file_location("badge_drift_audit", MODULE_PATH)
assert SPEC and SPEC.loader
AUDIT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)


def test_audit_reports_shared_and_repository_specific_badges(tmp_path):
    left = tmp_path / "left.md"
    right = tmp_path / "right.md"
    shared = "[![Agent](https://img.shields.io/badge/agent-ready)](https://example.test/agent)"
    left.write_text("# FSA\\n\\n" + shared + "\\n[![CI](https://github.com/acme/fsa/actions/workflows/ci.yml/badge.svg)](https://github.com/acme/fsa/actions/workflows/ci.yml)\\n", encoding="utf-8")
    right.write_text("# Profile\\n\\n" + shared + "\\n[![Docs](https://github.com/acme/profile/actions/workflows/docs.yml/badge.svg)](https://github.com/acme/profile/actions/workflows/docs.yml)\\n", encoding="utf-8")

    report = AUDIT.audit(left, right, "fsa", "profile")

    assert report["mutations_performed"] is False
    assert len(report["shared_badge_image_urls"]) == 1
    assert report["only_in_left"][0]["workflow_file"] == "ci.yml"
    assert report["only_in_right"][0]["workflow_file"] == "docs.yml"
    assert report["workflow_badges_are_repository_specific"] is True


def test_audit_flags_certification_language_for_review_not_as_false(tmp_path):
    left = tmp_path / "left.md"
    right = tmp_path / "right.md"
    left.write_text("# FSA\\n[![KDE Eco certified](https://img.shields.io/badge/KDE-certified-green)](https://eco.kde.org/)\\n", encoding="utf-8")
    right.write_text("# Profile\\n[![KDE Eco guidance](https://img.shields.io/badge/KDE-guidance-green)](https://eco.kde.org/)\\n", encoding="utf-8")

    report = AUDIT.audit(left, right, "fsa", "profile")

    assert len(report["targets"][0]["semantic_review_badges"]) == 1
    assert report["targets"][1]["semantic_review_badges"] == []
    assert "not a determination that a claim is false" in report["notes"][2]


def test_audit_records_title_and_badge_positions_without_rewriting(tmp_path):
    left = tmp_path / "left.md"
    right = tmp_path / "right.md"
    left.write_text("---\\ntitle: Example\\n---\\n# Example\\n[![A](https://example.test/a.svg)](https://example.test)\\n", encoding="utf-8")
    right.write_text("# Other\\n", encoding="utf-8")

    report = AUDIT.audit(left, right, "left", "right")

    assert report["targets"][0]["first_h1_line"] == 4
    assert report["targets"][0]["first_badge_line"] == 5
    assert report["mutations_performed"] is False


def test_duplicate_badge_urls_are_counted_as_distinct_occurrences(tmp_path):
    left = tmp_path / "left.md"
    right = tmp_path / "right.md"
    badge = "[![Agent](https://img.shields.io/badge/agent-ready)](https://example.test/agent)"
    left.write_text("# FSA\\n" + badge + "\\n" + badge + "\\n", encoding="utf-8")
    right.write_text("# Profile\\n" + badge + "\\n", encoding="utf-8")

    report = AUDIT.audit(left, right, "fsa", "profile")

    assert report["targets"][0]["badge_count"] == 2
    assert report["targets"][1]["badge_count"] == 1
    assert len(report["shared_badge_image_urls"]) == 1
    assert len(report["only_in_left"]) == 1
    assert report["only_in_right"] == []
