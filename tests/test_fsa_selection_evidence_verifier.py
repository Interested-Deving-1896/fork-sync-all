from datetime import datetime, timezone
import hashlib
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "fsa_selection_evidence_verifier.py"
spec = importlib.util.spec_from_file_location("selection_verifier", MODULE)
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)

class Replay:
    def __init__(self, result=True):
        self.result, self.calls = result, 0
    def claim(self, issuer, evidence_id, audience, expires_at):
        self.calls += 1
        return self.result

def fixture():
    payload = {"schema_version":"1.0","issuer":"collector.example/fsa-readonly-v1",
      "evidence_id":"ev-20261211-0001","policy_bundle_revision":"policy-sha-123",
      "source":{"provider":"github","host":"github.com","repository":"owner/repo",
        "ref":"refs/heads/main","sha":"a"*40},
      "selection":{"query":"labels:approved","scope":"repo:owner/repo",
        "pagination_complete":True,"inventory_complete":True,"item_ids":["PR:1","PR:2"]},
      "audience":"fsa://fork-sync-all/selection-policy","correlation_id":"operation-123",
      "issued_at":"2026-12-11T11:55:00Z","expires_at":"2026-12-11T12:05:00Z","payload_digest":""}
    unsigned=dict(payload); unsigned.pop("payload_digest")
    payload["payload_digest"]=hashlib.sha256(v.canonical_json(unsigned)).hexdigest()
    return {"payload":payload,"signature":{"algorithm":"Ed25519","key_id":"fixture-key-1","value":"fixture-signature"}}

def expected(e):
    p=e["payload"]
    return {k:p[k] for k in ("policy_bundle_revision","source","selection","audience","correlation_id")}

def auth_ok(issuer,key_id,message,signature):
    return issuer=="collector.example/fsa-readonly-v1" and key_id=="fixture-key-1" and bool(message) and signature=="fixture-signature"

def rejected(e, exp, auth, replay, code):
    try: v.verify_selection_evidence(e,exp,auth,replay,now=NOW)
    except ValueError as exc: assert str(exc)==code
    else: raise AssertionError("invalid evidence accepted")

def test_positive_returns_verified_typed_evidence():
    e=fixture(); result=v.verify_selection_evidence(e,expected(e),auth_ok,Replay(),now=NOW)
    assert result["verification"]=="verified" and result["selection"]["item_ids"]==["PR:1","PR:2"]

def test_caller_asserted_verified_flag_is_not_an_envelope():
    e=fixture(); e["verified"]=True
    rejected(e,expected(e),auth_ok,Replay(),"ENVELOPE_SHAPE_INVALID")

def test_tampered_payload_digest_rejected():
    e=fixture(); e["payload"]["selection"]["item_ids"].append("PR:3")
    rejected(e,expected(e),auth_ok,Replay(),"PAYLOAD_DIGEST_MISMATCH")

def test_wrong_source_binding_rejected():
    e=fixture(); exp=expected(e); exp["source"]=dict(exp["source"],sha="b"*40)
    rejected(e,exp,auth_ok,Replay(),"EVIDENCE_BINDING_MISMATCH")

def test_incomplete_pagination_rejected():
    e=fixture(); e["payload"]["selection"]["pagination_complete"]=False
    rejected(e,expected(e),auth_ok,Replay(),"INVENTORY_INCOMPLETE")

def test_untrusted_signature_rejected():
    e=fixture(); rejected(e,expected(e),lambda *args:False,Replay(),"SIGNATURE_UNTRUSTED")

def test_expired_evidence_rejected():
    e=fixture(); e["payload"]["expires_at"]="2026-12-11T11:59:00Z"
    unsigned=dict(e["payload"]); unsigned.pop("payload_digest")
    e["payload"]["payload_digest"]=hashlib.sha256(v.canonical_json(unsigned)).hexdigest()
    rejected(e,expected(e),auth_ok,Replay(),"EVIDENCE_EXPIRED_OR_INVALID")

def test_replay_rejected():
    e=fixture(); rejected(e,expected(e),auth_ok,Replay(False),"EVIDENCE_REPLAYED")

def test_authenticator_failure_is_closed():
    e=fixture()
    def unavailable(*args): raise RuntimeError("offline")
    rejected(e,expected(e),unavailable,Replay(),"AUTHENTICATOR_UNAVAILABLE")

def test_replay_store_failure_is_closed():
    e=fixture()
    class Broken(Replay):
        def claim(self,*args): raise RuntimeError("offline")
    rejected(e,expected(e),auth_ok,Broken(),"REPLAY_STORE_UNAVAILABLE")
