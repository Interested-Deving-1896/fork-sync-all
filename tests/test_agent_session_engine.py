from __future__ import annotations
import importlib.util,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("agent_session_engine",ROOT/"scripts"/"agent_session_engine.py")
M=importlib.util.module_from_spec(SPEC); assert SPEC and SPEC.loader; SPEC.loader.exec_module(M)
def snap(**kw):
 d={"schema_version":1,"snapshot_id":"s1","observed_at":"2026-12-13T20:00:00Z","provider":"github-copilot","account":"acct","repository":"owner/repo","session_id":"session-1","state":"active","session_mode":"autopilot","tool_approval_mode":"manual","capabilities":{"stop_session":"unknown"},"events":[{"event_id":"e1","event_type":"started","occurred_at":"2026-12-13T19:59:00Z","sequence":1,"reported_state":"active"}],"requested_intents":[{"intent":"stop","capability":"stop_session"}],"provenance":{"source":"test","source_revision":"fixture-v1"}}
 d.update(kw); return d
def test_denied_read_only_projection():
 r=M.normalize_snapshot(snap()); assert not r["authorization"]["execution_authorized"] and r["side_effects"]["read_only"] and not r["side_effects"]["provider_writes"] and not r["requested_intents"][0]["execution_performed"]
def test_modes_are_independent():
 r=M.normalize_snapshot(snap(session_mode="plan",tool_approval_mode="unconditional")); assert (r["session_mode"],r["tool_approval_mode"])==("plan","unconditional")
def test_unknown_capability_stays_unknown():
 assert M.normalize_snapshot(snap())["requested_intents"][0]["status"]=="unknown"
def test_human_mediated_capability_preserved():
 r=M.normalize_snapshot(snap(capabilities={"logs":"human_mediated"},requested_intents=[])); assert r["capabilities"]["logs"]=="human_mediated"
def test_duplicate_events_deduplicated():
 e=snap()["events"][0]; r=M.normalize_snapshot(snap(events=[e,e])); assert len(r["events"])==1 and r["duplicate_event_ids"]==["e1"]
def test_out_of_order_events_marked_unverified():
 es=[{"event_id":"e2","event_type":"active","occurred_at":"2026-12-13T20:00:00Z","sequence":2},{"event_id":"e1","event_type":"created","occurred_at":"2026-12-13T19:00:00Z","sequence":1}]
 r=M.normalize_snapshot(snap(events=es)); assert r["event_ordering"]=="unverified" and r["events"][0]["event_id"]=="e2"
def test_missing_identity_rejected():
 d=snap(); d.pop("session_id")
 try: M.normalize_snapshot(d)
 except M.SnapshotError as e: assert "session_id" in str(e)
 else: raise AssertionError("missing identity accepted")
def test_sensitive_fields_rejected():
 for k in ("prompt","transcript","chain_of_thought","tool_arguments","token"):
  try: M.normalize_snapshot(snap(**{k:"private"}))
  except M.SnapshotError: pass
  else: raise AssertionError(k+" accepted")
def test_unknown_state_rejected():
 try: M.normalize_snapshot(snap(state="probably_done"))
 except M.SnapshotError: pass
 else: raise AssertionError("state guessed")
def test_invalid_capability_rejected():
 try: M.normalize_snapshot(snap(capabilities={"stop_session":"yes"}))
 except M.SnapshotError: pass
 else: raise AssertionError("invalid capability accepted")
def test_completion_is_not_verification():
 r=M.normalize_snapshot(snap(state="completed")); assert not r["verification"]["session_completion_is_task_verification"] and not r["verification"]["agent_output_is_verified_evidence"] and r["verification"]["independent_verification_required"]
def test_fixture_keeps_live_controls_unknown():
 f=json.loads((ROOT/"tests"/"fixtures"/"agent-session-basic.json").read_text()); r=M.normalize_snapshot(f); assert r["capabilities"]["start_session"]=="unknown" and r["capabilities"]["stop_session"]=="unknown" and not r["privacy"]["transcripts_ingested"] and not r["side_effects"]["network_calls"]
def test_event_identity_is_session_scoped():
 a=M.normalize_snapshot(snap()); b=M.normalize_snapshot(snap(session_id="session-2")); assert a["events"][0]["normalized_event_id"]!=b["events"][0]["normalized_event_id"]
