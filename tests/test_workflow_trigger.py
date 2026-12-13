import importlib.util
from pathlib import Path
import pytest
p=Path(__file__).resolve().parents[1]/"scripts"/"workflow_trigger.py"
s=importlib.util.spec_from_file_location("workflow_trigger",p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
def fixture():
 return ({"provider":"github","repository":"acme/app","source_revision":"abc123","collected_at":"2026-12-13T12:00:00Z","coverage":"complete","workflows":[{"workflow_id":"build.yml","source_revision":"abc123","triggers":[{"trigger_id":"push-main","event_type":"push","branch":["main"]},{"trigger_id":"release-tags","event_type":"push","tag":["v*"]}]}]},
 {"provider":"github","repository":"acme/app","event_id":"delivery-1","event_type":"push","branch":"main","tag":"","paths":["src/app.py"]})
def test_match_is_deterministic_and_read_only():
 snap,event=fixture(); a=m.evaluate_snapshot(snap,event); assert a==m.evaluate_snapshot(snap,event)
 assert a["results"][0]["state"]=="matched" and a["dispatch_authorized"] is False and a["dispatch_performed"] is False
def test_stale_revision_is_not_matched():
 snap,event=fixture(); snap["workflows"][0]["source_revision"]="old"
 assert m.evaluate_snapshot(snap,event)["results"][0]["state"]=="stale"
def test_dynamic_trigger_is_incomplete():
 snap,event=fixture(); snap["workflows"][0]["triggers"]=[{"trigger_id":"expr","dynamic":True}]
 assert m.evaluate_snapshot(snap,event)["results"][0]["state"]=="incomplete"
def test_negative_patterns_are_unsupported():
 snap,event=fixture(); snap["workflows"][0]["triggers"]=[{"trigger_id":"paths","paths":["src/**","!src/vendor/**"]}]
 assert m.evaluate_snapshot(snap,event)["results"][0]["state"]=="unsupported"
def test_scope_mismatch_fails_closed():
 snap,event=fixture(); event["repository"]="acme/other"
 with pytest.raises(m.TriggerSnapshotError,match="exactly match"): m.evaluate_snapshot(snap,event)
def test_missing_path_evidence_is_incomplete():
 snap,event=fixture(); snap["workflows"][0]["triggers"]=[{"trigger_id":"paths","paths":["src/**"]}]; event.pop("paths")
 assert m.evaluate_snapshot(snap,event)["results"][0]["state"]=="incomplete"
def test_multiple_matching_rules_are_ambiguous():
 snap,event=fixture(); snap["workflows"][0]["triggers"].append({"trigger_id":"any","event_type":"push"})
 assert m.evaluate_snapshot(snap,event)["results"][0]["state"]=="ambiguous"
def test_provider_mismatch_fails_closed():
 snap,event=fixture(); event["provider"]="gitlab"
 with pytest.raises(m.TriggerSnapshotError): m.evaluate_snapshot(snap,event)
