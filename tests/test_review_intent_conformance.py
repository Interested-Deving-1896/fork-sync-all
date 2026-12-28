"""Cross-engine conformance for the shared versioned review-intent contract."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_review_intent_schema_is_shared_without_drift():
    reviewer = json.loads((ROOT / "schemas/reviewer-evidence.schema.json").read_text())
    readiness = json.loads((ROOT / "schemas/ready-to-merge-register.schema.json").read_text())
    shared_intent = reviewer["properties"]["review_intent"]
    assert shared_intent == readiness["$defs"]["candidate"]["properties"]["review_intent"]
    independent_schema = ROOT / "schemas/independent-review-request.schema.json"
    if independent_schema.exists():
        independent = json.loads(independent_schema.read_text())
        assert shared_intent == independent["properties"]["review_intent"]


def test_review_engines_share_taxonomy_and_execution_boundaries():
    reviewer = load("reviewer_evidence", "scripts/reviewer/review-evidence.py")
    readiness = load("agnostic_ready_to_merge", "scripts/agnostic-ready-to-merge.py")
    independent_script = ROOT / "scripts/independent_review.py"
    engines = [readiness]
    if independent_script.exists():
        engines.append(load("independent_review", "scripts/independent_review.py"))
    for field in ("REVIEW_KINDS", "REVIEW_MODES", "REVIEW_SCOPES", "REVIEW_OUTPUTS", "REQUIRED_ACTIONS",
                  "ACTION_BOUNDARIES", "ACTION_ACTORS"):
        expected = getattr(reviewer, field)
        for engine in engines:
            assert getattr(engine, field) == expected
