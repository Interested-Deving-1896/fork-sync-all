from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("storage_profile_select", ROOT / "scripts" / "storage-profile-select.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)
FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "storage" / "selection-input.json").read_text(encoding="utf-8"))


def test_lowest_eligible_ram_tier_is_selected_when_explicitly_permitted():
    result = MODULE.evaluate(copy.deepcopy(FIXTURE))
    assert result["selected_profile_ref"] == "ram:fixture@r1"
    assert result["eligible_chain"] == ["ram:fixture@r1", "persistent:fixture@r1"]
    assert result["execution"]["mutation_enabled"] is False


def test_volatile_storage_is_skipped_when_workload_does_not_accept_it():
    data = copy.deepcopy(FIXTURE)
    data["policy"]["requirements"]["accepts_volatile"] = False
    result = MODULE.evaluate(data)
    assert result["selected_profile_ref"] == "persistent:fixture@r1"
    assert "volatile-storage-not-permitted" in result["evaluated_tiers"][0]["reasons"]


def test_persistent_requirement_never_falls_back_to_ram():
    data = copy.deepcopy(FIXTURE)
    data["policy"]["requirements"]["durability"] = "persistent"
    data["policy"]["requirements"]["accepts_volatile"] = False
    result = MODULE.evaluate(data)
    assert result["selected_profile_ref"] == "persistent:fixture@r1"
    assert "durability-requirement-not-met" in result["evaluated_tiers"][0]["reasons"]


def test_insufficient_ram_headroom_selects_next_explicit_tier():
    data = copy.deepcopy(FIXTURE)
    data["profiles"]["ram:fixture@r1"]["capacity"]["headroom_bytes"] = 1
    result = MODULE.evaluate(data)
    assert result["selected_profile_ref"] == "persistent:fixture@r1"
    assert "insufficient-headroom" in result["evaluated_tiers"][0]["reasons"]


def test_stale_ram_profile_is_not_selected():
    data = copy.deepcopy(FIXTURE)
    data["profiles"]["ram:fixture@r1"]["freshness"]["state"] = "stale"
    result = MODULE.evaluate(data)
    assert result["selected_profile_ref"] == "persistent:fixture@r1"


def test_critical_ram_pressure_is_not_selected():
    data = copy.deepcopy(FIXTURE)
    data["profiles"]["ram:fixture@r1"]["memory_pressure"]["state"] = "critical"
    result = MODULE.evaluate(data)
    assert result["selected_profile_ref"] == "persistent:fixture@r1"


def test_no_eligible_tier_fails_closed():
    data = copy.deepcopy(FIXTURE)
    data["policy"]["requirements"]["accepts_volatile"] = False
    data["policy"]["tiers"] = data["policy"]["tiers"][:1]
    result = MODULE.evaluate(data)
    assert result["status"] == "unavailable"
    assert result["selected_profile_ref"] is None


def test_duplicate_tier_ranks_are_rejected():
    data = copy.deepcopy(FIXTURE)
    data["policy"]["tiers"][1]["rank"] = 0
    try:
        MODULE.evaluate(data)
    except MODULE.SelectionError as exc:
        assert "unique" in str(exc)
    else:
        raise AssertionError("duplicate tier ranks were accepted")


def test_volatile_acceptance_does_not_override_durable_requirement():
    data = copy.deepcopy(FIXTURE)
    data["policy"]["requirements"]["durability"] = "persistent"
    try:
        MODULE.evaluate(data)
    except MODULE.SelectionError as exc:
        assert "cannot override" in str(exc)
    else:
        raise AssertionError("conflicting durability policy was accepted")


def test_disabled_chain_exposes_only_selected_tier():
    data = copy.deepcopy(FIXTURE)
    data["policy"]["transition_policy"]["chain_enabled"] = False
    result = MODULE.evaluate(data)
    assert result["selected_profile_ref"] == "ram:fixture@r1"
    assert result["eligible_chain"] == ["ram:fixture@r1"]


def test_implicit_data_movement_policy_is_rejected():
    data = copy.deepcopy(FIXTURE)
    data["policy"]["transition_policy"]["data_movement"] = "automatic"
    try:
        MODULE.evaluate(data)
    except MODULE.SelectionError as exc:
        assert "implicit data movement" in str(exc)
    else:
        raise AssertionError("implicit data movement policy was accepted")
