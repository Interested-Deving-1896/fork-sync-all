"""Unit tests for provider-neutral Focus and Loop Engine primitives."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = ROOT / "scripts" / "engines"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ENGINE_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_focus_scope_dependencies_and_checkpoint():
    focus = _load("focus_engine")
    objective = focus.Objective(
        "obj-1", "Ship safe engine contract", ("unit tests pass", "review complete"),
        priority=1, scope_tags=frozenset({"engine"}),
    )
    eligible = focus.WorkItem("w-1", "Add contract", tags=frozenset({"engine"}))
    unrelated = focus.WorkItem("w-2", "Unrelated task", tags=frozenset({"docs"}))
    blocked = focus.WorkItem("w-3", "Dependent task", tags=frozenset({"engine"}), dependency_ids=("w-0",))
    ranked = focus.rank_work(objective, [unrelated, blocked, eligible])
    assert ranked[0].work_id == "w-1"
    assert ranked[1].state == focus.FocusState.OUT_OF_SCOPE
    assert ranked[2].state == focus.FocusState.BLOCKED
    incomplete = focus.Checkpoint("obj-1", ("unit tests pass",), ("run-1",))
    complete = focus.Checkpoint("obj-1", ("unit tests pass", "review complete"), ("run-1",))
    assert not focus.checkpoint_ready(objective, incomplete)
    assert focus.checkpoint_ready(objective, complete)


def test_focus_validates_objective_and_cost():
    focus = _load("focus_engine")
    try:
        focus.Objective("", "x", ("criterion",))
        assert False, "empty objective id must fail"
    except ValueError:
        pass
    try:
        focus.WorkItem("w", "x", estimated_cost=-1)
        assert False, "negative cost must fail"
    except ValueError:
        pass


def test_loop_fingerprint_is_stable_and_order_independent():
    loop = _load("loop_engine")
    assert loop.fingerprint("sync", {"a": 1, "b": 2}) == loop.fingerprint("sync", {"b": 2, "a": 1})


def test_loop_warns_then_stops_repeated_operation():
    loop = _load("loop_engine")
    fp = loop.fingerprint("inspect", {"repo": "owner/repo"})
    first = loop.OperationRecord("op-1", fp)
    second = loop.OperationRecord("op-2", fp)
    assert loop.assess_operation(second, [first]).decision == loop.LoopDecision.WARN
    third = loop.OperationRecord("op-3", fp)
    assert loop.assess_operation(third, [first, second]).decision == loop.LoopDecision.STOP


def test_loop_stops_unchanged_failure_and_allows_changed_input():
    loop = _load("loop_engine")
    fp = loop.fingerprint("test", {"target": "same"})
    old = loop.OperationRecord("op-1", fp, "failure-1", failed=True, changed_state=False)
    candidate = loop.OperationRecord("op-2", fp, "failure-1", failed=True, changed_state=False)
    assert loop.assess_operation(candidate, [old]).decision == loop.LoopDecision.STOP
    changed_fp = loop.fingerprint("test", {"target": "changed"})
    changed = loop.OperationRecord("op-3", changed_fp, "failure-2", failed=True, changed_state=False)
    assert loop.assess_operation(changed, [old]).decision == loop.LoopDecision.ALLOW
