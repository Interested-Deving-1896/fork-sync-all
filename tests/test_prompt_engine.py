import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prompt_engine as engine


def registry():
    return {"schema_version": 1, "prompts": [{
        "id": "test.summary", "version": "1.0.0", "name": "Summary",
        "description": "Test prompt", "category": "test", "status": "active",
        "owner": "test-suite", "tags": ["test", "read-only"],
        "template": "Summarize {{target}} in {{style}} style.",
        "parameters": [
            {"name": "target", "type": "string", "required": True},
            {"name": "style", "type": "enum", "required": False,
             "default": "brief", "enum": ["brief", "detailed"]},
        ],
    }]}


def must_fail(fn):
    try:
        fn()
    except engine.PromptError:
        return
    raise AssertionError("invalid prompt input unexpectedly accepted")


def test_checked_in_catalogue_and_schema_are_valid_json_and_catalogue_contract():
    root = Path(__file__).resolve().parents[1]
    catalogue = json.loads((root / "config/prompt-engine/catalogue.json").read_text(encoding="utf-8"))
    schema = json.loads((root / "schema/prompt-engine.schema.json").read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("2020-12/schema")
    assert len(engine.validate_registry(catalogue)) == 3


def test_catalogue_render_pins_version_applies_default_and_never_executes():
    result = engine.render_catalogue(registry(), "test.summary", "1.0.0", {"target": "repo"})
    assert result["prompt_text"] == "Summarize repo in brief style."
    assert result["source"] == {"type": "catalogue", "id": "test.summary", "version": "1.0.0"}
    assert result["execution_requested"] is False
    assert result["authorization"] == "not_evaluated"
    assert result["backend"] is None


def test_unknown_versions_parameters_missing_values_and_bad_types_fail_closed():
    must_fail(lambda: engine.render_catalogue(registry(), "test.summary", "2.0.0", {"target": "repo"}))
    must_fail(lambda: engine.render_catalogue(registry(), "test.summary", "1.0.0", {"target": "repo", "x": 1}))
    must_fail(lambda: engine.render_catalogue(registry(), "test.summary", "1.0.0", {}))
    must_fail(lambda: engine.render_catalogue(registry(), "test.summary", "1.0.0", {"target": 9}))
    must_fail(lambda: engine.render_catalogue(registry(), "test.summary", "1.0.0", {"target": "repo", "style": "unsafe"}))


def test_duplicate_versions_and_unknown_placeholders_are_rejected():
    data = registry()
    data["prompts"].append(dict(data["prompts"][0]))
    must_fail(lambda: engine.validate_registry(data))
    data = registry()
    data["prompts"][0]["template"] += " {{missing}}"
    must_fail(lambda: engine.validate_registry(data))


def test_catalogue_requires_owner_and_unique_nonempty_tags():
    data = registry()
    data["prompts"][0]["owner"] = ""
    must_fail(lambda: engine.validate_registry(data))
    data = registry()
    data["prompts"][0]["tags"] = ["test", "test"]
    must_fail(lambda: engine.validate_registry(data))


def test_deprecated_prompts_cannot_be_invoked():
    data = registry()
    data["prompts"][0]["status"] = "deprecated"
    must_fail(lambda: engine.render_catalogue(data, "test.summary", "1.0.0", {"target": "repo"}))


def test_parameter_content_is_literal_and_never_executes():
    value = "$(touch /tmp/prompt-engine-must-not-execute)"
    result = engine.render_catalogue(registry(), "test.summary", "1.0.0", {"target": value})
    assert value in result["prompt_text"]
    assert result["execution_requested"] is False
    assert result["backend"] is None


def test_duplicate_enum_choices_are_rejected():
    data = registry()
    data["prompts"][0]["parameters"][1]["enum"] = ["brief", "brief"]
    must_fail(lambda: engine.validate_registry(data))


def test_duplicate_parameter_names_are_rejected():
    data = registry()
    data["prompts"][0]["parameters"].append(dict(data["prompts"][0]["parameters"][0]))
    must_fail(lambda: engine.validate_registry(data))


def test_ad_hoc_preview_is_non_executing_and_size_limited():
    result = engine.render_ad_hoc("Review this design")
    assert result["source"] == {"type": "ad_hoc"}
    assert result["execution_requested"] is False
    assert result["authorization"] == "not_evaluated"
    must_fail(lambda: engine.render_ad_hoc(" "))
    must_fail(lambda: engine.render_ad_hoc("x" * (engine.MAX_PROMPT_CHARS + 1)))


def test_catalogue_search_filters_predefined_prompts():
    root = Path(__file__).resolve().parents[1]
    data = json.loads((root / "config/prompt-engine/catalogue.json").read_text(encoding="utf-8"))
    result = engine.list_catalogue(data, query="read-only", category="repository-audit")
    assert [item["id"] for item in result["prompts"]] == ["repository.health.read-only"]


def test_cli_ad_hoc_supports_stdin_and_text_file(tmp_path):
    script = Path(engine.__file__)
    piped = subprocess.run([sys.executable, str(script), "ad-hoc", "--stdin"],
                           input="multi-line\nprompt", capture_output=True, text=True)
    assert piped.returncode == 0, piped.stderr
    assert json.loads(piped.stdout)["prompt_text"] == "multi-line\nprompt"
    source = tmp_path / "prompt.txt"
    source.write_text("file prompt", encoding="utf-8")
    from_file = subprocess.run([sys.executable, str(script), "ad-hoc", "--text-file", str(source)],
                               capture_output=True, text=True)
    assert from_file.returncode == 0, from_file.stderr
    assert json.loads(from_file.stdout)["prompt_text"] == "file prompt"


def test_cli_validate_and_render(tmp_path):
    path = tmp_path / "catalogue.json"
    path.write_text(json.dumps(registry()), encoding="utf-8")
    script = Path(engine.__file__)
    valid = subprocess.run([sys.executable, str(script), "validate", "--registry", str(path)],
                           capture_output=True, text=True)
    assert valid.returncode == 0, valid.stderr
    rendered = subprocess.run([sys.executable, str(script), "render", "--registry", str(path),
                               "--id", "test.summary", "--version", "1.0.0",
                               "--params", '{"target":"repo"}'],
                              capture_output=True, text=True)
    assert rendered.returncode == 0, rendered.stderr
    assert json.loads(rendered.stdout)["prompt_text"] == "Summarize repo in brief style."
    listed = subprocess.run([sys.executable, str(script), "list", "--registry", str(path),
                             "--query", "summary"], capture_output=True, text=True)
    assert listed.returncode == 0, listed.stderr
    assert json.loads(listed.stdout)["prompts"][0]["id"] == "test.summary"
    ad_hoc = subprocess.run([sys.executable, str(script), "ad-hoc", "--text", "free text"],
                            capture_output=True, text=True)
    assert ad_hoc.returncode == 0, ad_hoc.stderr
    assert json.loads(ad_hoc.stdout)["source"] == {"type": "ad_hoc"}

def test_malformed_unhashable_status_and_parameter_type_fail_closed():
    data = registry()
    data["prompts"][0]["status"] = []
    must_fail(lambda: engine.validate_registry(data))
    data = registry()
    data["prompts"][0]["parameters"][0]["type"] = []
    must_fail(lambda: engine.validate_registry(data))

def test_schema_version_and_nonfinite_numbers_fail_closed():
    data = registry()
    data["schema_version"] = True
    must_fail(lambda: engine.validate_registry(data))
    data = registry()
    data["prompts"][0]["parameters"].append(
        {"name": "ratio", "type": "number", "default": float("nan")}
    )
    must_fail(lambda: engine.validate_registry(data))
