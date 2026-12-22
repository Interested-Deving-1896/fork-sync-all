from __future__ import annotations

import importlib.util
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("vouch_entry_builder", ROOT / "scripts" / "vouch_entry_builder.py")
BUILDER = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(BUILDER)


def test_untrusted_quotes_and_python_payload_remain_plain_yaml_data():
    payload = "'; __import__('os').system('echo SHOULD_NOT_RUN'); #"
    values = [
        "contributor", "3", "individual", payload, "maintainer", payload,
        "github-user", payload, payload, "declaration", "none", "[]", payload,
    ]
    entry = BUILDER.build_entry(values)
    assert entry["role"] == payload
    assert entry["url"] == payload
    assert entry["platforms"]["gitlab"] == payload
    assert entry["platforms"]["codeberg"] == payload
    assert entry["notes"] == payload
    decoded = yaml.safe_load(yaml.safe_dump(entry))
    assert decoded == entry


def test_dispatch_workflows_must_be_json_array_of_strings():
    values = ["handle", "3", "individual", "Contributor", "maintainer", "", "", "", "",
              "declaration", "none", "__import__('os').system('echo unsafe')", ""]
    try:
        BUILDER.build_entry(values)
    except ValueError as exc:
        assert "JSON" in str(exc) or "dispatch_workflows" in str(exc)
    else:
        raise AssertionError("non-JSON workflow payload accepted")


def test_entry_rejects_invalid_tier_type_and_dispatch_scope():
    base = ["handle", "3", "individual", "Contributor", "maintainer", "", "", "", "",
            "declaration", "none", "[]", ""]
    for index, value in ((1, "0"), (2, "script"), (10, "writer")):
        candidate = list(base)
        candidate[index] = value
        try:
            BUILDER.build_entry(candidate)
        except ValueError:
            pass
        else:
            raise AssertionError(f"invalid value accepted at field {index}")
