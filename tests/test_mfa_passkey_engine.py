#!/usr/bin/env python3
"""Security and contract tests for UAAPI's passkey engine."""
import base64, importlib.util, json, pathlib, sys, unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fsa-api" / "core" / "engines" / "mfa_passkey"))
import passkey_authentication as engine
from passkey_authentication import (PasskeyConfig, begin_authentication, begin_registration,
    finish_authentication, finish_registration)

def b64(v): return base64.urlsafe_b64encode(v).rstrip(b"=").decode()

class Ceremonies:
    def __init__(self): self.data = {}
    def create(self, cid, payload, expiry): self.data[cid] = (dict(payload), expiry)
    def consume(self, cid, now):
        item = self.data.pop(cid, None)
        return item[0] if item and now <= item[1] else None

class Credentials:
    def __init__(self): self.data = {}
    def list_for_principal(self, tenant, principal):
        return [x for (t, _), x in self.data.items() if t == tenant and x["principal_id"] == principal]
    def get_by_credential_id(self, tenant, cid): return self.data.get((tenant, cid))
    def add_credential(self, tenant, rec):
        key = (tenant, rec["credential_id"])
        if key in self.data: raise ValueError("duplicate")
        self.data[key] = dict(rec)
    def update_after_authentication(self, tenant, cid, old, new, device, backed, used):
        rec = self.data.get((tenant, cid))
        if rec is None or rec["sign_count"] != old: return False
        rec.update(sign_count=new, credential_device_type=device, credential_backed_up=backed, last_used_at=used)
        return True

class FakeLib:
    def __init__(self):
        self.reg = Mock(); self.auth = Mock()
        self.AttestationConveyancePreference = SimpleNamespace(NONE="none")
        self.ResidentKeyRequirement = SimpleNamespace(REQUIRED="required")
        self.UserVerificationRequirement = SimpleNamespace(REQUIRED="required")
        self.AuthenticatorSelectionCriteria = lambda **kw: SimpleNamespace(**kw)
        self.PublicKeyCredentialDescriptor = lambda **kw: SimpleNamespace(**kw)
    def options_to_json(self, obj): return json.dumps(obj)
    def generate_registration_options(self, **kw):
        self.reg_args = kw
        return {"challenge": b64(kw["challenge"]), "attestation": kw["attestation"],
            "authenticatorSelection": {"residentKey": kw["authenticator_selection"].resident_key,
                "userVerification": kw["authenticator_selection"].user_verification}}
    def generate_authentication_options(self, **kw):
        self.auth_args = kw
        return {"challenge": b64(kw["challenge"]), "userVerification": kw["user_verification"],
            "allowCredentials": [{"id": b64(x.id)} for x in kw["allow_credentials"]]}
    def mapping(self):
        return {"generate_registration_options": self.generate_registration_options,
            "generate_authentication_options": self.generate_authentication_options,
            "options_to_json": self.options_to_json, "verify_registration_response": self.reg,
            "verify_authentication_response": self.auth,
            "AttestationConveyancePreference": self.AttestationConveyancePreference,
            "AuthenticatorSelectionCriteria": self.AuthenticatorSelectionCriteria,
            "PublicKeyCredentialDescriptor": self.PublicKeyCredentialDescriptor,
            "ResidentKeyRequirement": self.ResidentKeyRequirement,
            "UserVerificationRequirement": self.UserVerificationRequirement}

class PasskeyEngineTests(unittest.TestCase):
    def setUp(self):
        self.config = PasskeyConfig("example.com", "Example", "https://login.example.com")
        self.ceremonies, self.credentials, self.lib = Ceremonies(), Credentials(), FakeLib()
        self.patch = patch.object(engine, "_library", return_value=self.lib.mapping())
        self.patch.start(); self.addCleanup(self.patch.stop)
        self.handle = bytes(range(1, 17))
    def enroll_start(self, now=1000, reauth=950):
        return begin_registration(config=self.config, ceremony_store=self.ceremonies,
            credential_store=self.credentials, tenant_id="tenant-a", principal_id="user-1",
            user_name="user-one", user_handle=self.handle, session_binding="trusted-session",
            trusted_reauth_at=reauth, now=now)
    def add_credential(self):
        cid = b64(b"credential-1")
        self.credentials.add_credential("tenant-a", {"principal_id":"user-1", "user_handle":b64(self.handle),
            "credential_id":cid, "credential_public_key":b64(b"public-key"), "sign_count":4,
            "credential_device_type":"single_device", "credential_backed_up":False, "transports":["usb"],
            "rp_id":"example.com"})
        return cid
    def auth_start(self, **kw):
        return begin_authentication(config=self.config, ceremony_store=self.ceremonies,
            credential_store=self.credentials, tenant_id="tenant-a", session_binding="trusted-session",
            now=1000, **kw)
    def test_rp_origin_scope_and_https(self):
        for cfg in (PasskeyConfig("bad.example.net","x","https://login.example.com"),
            PasskeyConfig("example.com","x","http://login.example.com"),
            PasskeyConfig("example.com","x","https://login.example.com/"),
            PasskeyConfig("example.com","x","https://login.example.com:443")):
            with self.assertRaises(ValueError): cfg.validate()
        PasskeyConfig("localhost","Local","http://localhost:8080").validate()
    def test_registration_options_require_uv_resident_key_and_none_attestation(self):
        out = self.enroll_start()
        self.assertEqual(out["public_key"]["authenticatorSelection"]["userVerification"], "required")
        self.assertEqual(out["public_key"]["authenticatorSelection"]["residentKey"], "required")
        self.assertEqual(out["public_key"]["attestation"], "none")
        self.assertNotIn("trusted-session", json.dumps(self.ceremonies.data[out["ceremony_id"]][0]))
    def test_enrollment_needs_recent_trusted_reauth(self):
        for ts in (699, 1001, True):
            with self.assertRaises(ValueError): self.enroll_start(now=1000, reauth=ts)
    def test_registration_verifies_and_persists_public_key_only(self):
        self.lib.reg.return_value = SimpleNamespace(credential_id=b"credential-1",
            credential_public_key=b"public-key", sign_count=0,
            credential_device_type=SimpleNamespace(value="single_device"),
            credential_backed_up=False, user_verified=True)
        start = self.enroll_start()
        out = finish_registration(config=self.config, ceremony_store=self.ceremonies,
            credential_store=self.credentials, tenant_id="tenant-a", ceremony_id=start["ceremony_id"],
            session_binding="trusted-session", credential={"id":b64(b"credential-1"),"response":{"transports":["usb"]}},
            now=1001)
        rec = self.credentials.get_by_credential_id("tenant-a", b64(b"credential-1"))
        self.assertTrue(out["passkey_enrolled"]); self.assertEqual(rec["credential_public_key"], b64(b"public-key"))
        self.assertNotIn("private_key", rec)
        self.assertTrue(self.lib.reg.call_args.kwargs["require_user_verification"])
    def test_registration_without_uv_is_rejected(self):
        self.lib.reg.return_value = SimpleNamespace(user_verified=False)
        start = self.enroll_start()
        with self.assertRaises(ValueError):
            finish_registration(config=self.config, ceremony_store=self.ceremonies, credential_store=self.credentials,
                tenant_id="tenant-a", ceremony_id=start["ceremony_id"], session_binding="trusted-session",
                credential={"id":b64(b"id"),"response":{}}, now=1001)
    def test_authentication_requires_uv_and_supports_discoverable_flow(self):
        out = self.auth_start()
        self.assertEqual(out["public_key"]["userVerification"], "required")
        self.assertEqual(out["public_key"]["allowCredentials"], [])
    def test_scoped_authentication_offers_only_current_tenant_credentials(self):
        cid = self.add_credential(); out = self.auth_start(principal_id="user-1")
        self.assertEqual(out["public_key"]["allowCredentials"][0]["id"], cid)
    def test_verified_assertion_produces_mfa_evidence_and_cas_update(self):
        cid = self.add_credential()
        self.lib.auth.return_value = SimpleNamespace(credential_id=b"credential-1", new_sign_count=5,
            credential_device_type=SimpleNamespace(value="single_device"), credential_backed_up=False, user_verified=True)
        start = self.auth_start(principal_id="user-1")
        out = finish_authentication(config=self.config, ceremony_store=self.ceremonies, credential_store=self.credentials,
            tenant_id="tenant-a", ceremony_id=start["ceremony_id"], session_binding="trusted-session",
            credential={"id":cid,"response":{"userHandle":b64(self.handle)}}, now=1001)
        self.assertTrue(out["identity_assertion"]["mfa_verified"])
        self.assertEqual(out["mfa_evidence"]["assurance"], "phishing-resistant-mfa")
        self.assertEqual(self.credentials.get_by_credential_id("tenant-a", cid)["sign_count"], 5)
        self.assertTrue(self.lib.auth.call_args.kwargs["require_user_verification"])
    def test_presence_without_uv_fails_closed(self):
        cid = self.add_credential(); self.lib.auth.return_value = SimpleNamespace(user_verified=False)
        start = self.auth_start()
        with self.assertRaises(ValueError):
            finish_authentication(config=self.config, ceremony_store=self.ceremonies, credential_store=self.credentials,
                tenant_id="tenant-a", ceremony_id=start["ceremony_id"], session_binding="trusted-session",
                credential={"id":cid,"response":{"userHandle":b64(self.handle)}}, now=1001)
    def test_challenge_is_single_use_expiring_and_session_tenant_bound(self):
        start = self.enroll_start()
        with self.assertRaises(ValueError):
            finish_registration(config=self.config, ceremony_store=self.ceremonies, credential_store=self.credentials,
                tenant_id="tenant-b", ceremony_id=start["ceremony_id"], session_binding="trusted-session",
                credential={"id":b64(b"id"),"response":{}}, now=1001)
        start = self.enroll_start()
        with self.assertRaises(ValueError):
            finish_registration(config=self.config, ceremony_store=self.ceremonies, credential_store=self.credentials,
                tenant_id="tenant-a", ceremony_id=start["ceremony_id"], session_binding="other",
                credential={"id":b64(b"id"),"response":{}}, now=1001)
        start = self.enroll_start()
        with self.assertRaises(ValueError):
            finish_registration(config=self.config, ceremony_store=self.ceremonies, credential_store=self.credentials,
                tenant_id="tenant-a", ceremony_id=start["ceremony_id"], session_binding="trusted-session",
                credential={"id":b64(b"id"),"response":{}}, now=start["expires_at"]+1)
    def test_credential_identity_handle_and_counter_must_match(self):
        cid = self.add_credential(); start = self.auth_start()
        with self.assertRaises(ValueError):
            finish_authentication(config=self.config, ceremony_store=self.ceremonies, credential_store=self.credentials,
                tenant_id="tenant-a", ceremony_id=start["ceremony_id"], session_binding="trusted-session",
                credential={"id":cid,"response":{"userHandle":b64(b"wrong")}}, now=1001)
        self.credentials.data[("tenant-a",cid)]["sign_count"] = -1
        start = self.auth_start()
        with self.assertRaises(ValueError):
            finish_authentication(config=self.config, ceremony_store=self.ceremonies, credential_store=self.credentials,
                tenant_id="tenant-a", ceremony_id=start["ceremony_id"], session_binding="trusted-session",
                credential={"id":cid,"response":{"userHandle":b64(self.handle)}}, now=1001)
    def test_manifest_and_schemas_parse_and_stay_preview(self):
        manifest = json.loads((ROOT/"fsa-api/core/engines/mfa_passkey/manifest.json").read_text())
        self.assertEqual(manifest["engine_id"], "agnostic-mfa-passkey-authentication")
        self.assertEqual(manifest["lifecycle"], "preview")
        for name in ("passkey-ceremony.schema.json","passkey-registration-result.schema.json",
            "passkey-authentication-evidence.schema.json","passkey-credential-record.schema.json",
            "passkey-registration-response.schema.json","passkey-authentication-response.schema.json"):
            schema = json.loads((ROOT/"fsa-api/core/contracts"/name).read_text())
            self.assertFalse(schema.get("additionalProperties", True))
        domain = json.loads((ROOT/"fsa-api/core/contracts/domain-engine.schema.json").read_text())
        self.assertIn("authenticated-mutate", domain["properties"]["operations"]["items"]["properties"]["access"]["enum"])
        ops = {x["operation_id"]: x for x in manifest["operations"]}
        self.assertEqual(ops["finish-registration"]["input_schema"], "contracts/passkey-registration-response.schema.json")
        self.assertEqual(ops["finish-authentication"]["input_schema"], "contracts/passkey-authentication-response.schema.json")

@unittest.skipUnless(importlib.util.find_spec("webauthn"), "pinned dependency installed by CI")
class DependencySmokeTests(unittest.TestCase):
    def test_real_library_exports_verifier_and_required_uv_options(self):
        lib = engine._library()
        options = lib["generate_registration_options"](rp_id="example.com", rp_name="Example",
            user_name="u", user_id=b"opaque-handle",
            authenticator_selection=lib["AuthenticatorSelectionCriteria"](
                resident_key=lib["ResidentKeyRequirement"].REQUIRED,
                user_verification=lib["UserVerificationRequirement"].REQUIRED),
            attestation=lib["AttestationConveyancePreference"].NONE)
        doc = json.loads(lib["options_to_json"](options))
        self.assertEqual(doc["authenticatorSelection"]["userVerification"], "required")

if __name__ == "__main__": unittest.main(verbosity=2)
