from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("parse_vouch_issue", ROOT / "scripts" / "parse_vouch_issue.py")
PARSER = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(PARSER)


def test_issue_fields_are_parsed_as_single_line_data():
    body = """### GitLab handle(s)
gitlab-user
### Codeberg handle
codeberg-user
### Canonical profile URL
https://example.invalid/profile
### Context / affiliation
not used
"""
    assert PARSER.parse_issue_body(body) == {
        "gitlab_handles": "gitlab-user",
        "codeberg_handle": "codeberg-user",
        "profile_url": "https://example.invalid/profile",
    }


def test_shell_and_python_payloads_remain_data_and_newlines_are_collapsed():
    payload = "'; __import__('os').system('echo SHOULD_NOT_RUN'); #"
    body = f"""### GitLab handle(s)
{payload}
second-line
### Codeberg handle
_No response_
### Canonical profile URL
{payload}
"""
    result = PARSER.parse_issue_body(body)
    assert result["gitlab_handles"] == payload + " second-line"
    assert result["profile_url"] == payload
    assert "\\n" not in result["profile_url"]


def test_oversized_issue_field_is_rejected():
    body = "### Canonical profile URL\\n" + ("x" * 2049) + "\\n"
    try:
        PARSER.parse_issue_body(body)
    except ValueError as exc:
        assert "2048" in str(exc)
    else:
        raise AssertionError("oversized issue field accepted")
