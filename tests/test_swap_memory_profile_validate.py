from __future__ import annotations
import copy, importlib.util, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("swap_memory_profile_validate",ROOT/"scripts"/"swap-memory-profile-validate.py")
MODULE=importlib.util.module_from_spec(SPEC); assert SPEC and SPEC.loader; SPEC.loader.exec_module(MODULE)
FIXTURES=ROOT/"tests"/"fixtures"/"storage"/"swap-memory"

def load(name): return json.loads((FIXTURES/name).read_text())

def test_all_four_subengines_validate():
    for name in ("swap-file.json","swap-partition.json","romfs.json","tarball.json"):
        assert MODULE.validate(load(name))["status"]=="valid"

def test_romfs_and_tarball_never_become_active_swap():
    for name in ("romfs.json","tarball.json"):
        item=load(name)
        assert MODULE.validate(item)["active_swap_backing_profile"] is False
        assert MODULE.validate(item)["requires_fresh_live_evidence_and_authorized_operation"] is True
        item["role"]="active_swap_backing"
        try: MODULE.validate(item)
        except MODULE.ProfileError: continue
        raise AssertionError(f"{name} was accepted as active swap")

def test_swap_file_requires_supported_filesystem():
    item=load("swap-file.json"); item["backing"]["file"]["filesystem_support"]="unknown"
    try: MODULE.validate(item)
    except MODULE.ProfileError: return
    raise AssertionError("unknown filesystem support accepted")

def test_partition_requires_swap_signature():
    item=load("swap-partition.json"); item["backing"]["partition"]["format_state"]="unknown"
    try: MODULE.validate(item)
    except MODULE.ProfileError: return
    raise AssertionError("unknown partition signature accepted")

def test_stale_or_unavailable_profile_fails_closed():
    for field,value in (("freshness",{"state":"stale"}),("availability","unknown")):
        item=load("swap-file.json"); item[field]=value
        try: MODULE.validate(item)
        except MODULE.ProfileError: continue
        raise AssertionError(f"{field}={value} accepted")

def test_contract_cannot_grant_authority_or_conversion():
    item=load("swap-file.json"); item["safety"]["authorization_granted"]=True
    try: MODULE.validate(item)
    except MODULE.ProfileError: return
    raise AssertionError("authorization grant accepted")

def test_backing_type_mismatch_rejected():
    item=load("tarball.json"); item["backing"]={"romfs":{"read_only":True}}
    try: MODULE.validate(item)
    except MODULE.ProfileError: return
    raise AssertionError("backing mismatch accepted")
