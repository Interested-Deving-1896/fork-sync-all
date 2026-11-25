import unittest
from scripts.agnostic_git_platform_connector import (
    Capability, CapabilityRecord, CapabilityRegistry, ErrorEnvelope, OperationResult,
    Provider, ProviderIdentity, SupportState, capability_allows, redact_url,
    validate_api_target, validate_instance_url, validate_redirect,
)

class ContractTests(unittest.TestCase):
    def test_identity_is_provider_and_instance_specific(self):
        identity = ProviderIdentity(Provider.GITHUB, "https://github.com", "github.com")
        self.assertEqual(identity.provider, Provider.GITHUB)
    def test_absent_capability_is_unknown_and_fails_closed(self):
        record = CapabilityRegistry().get(Capability.REPOSITORY_CREATE)
        self.assertEqual(record.state, SupportState.UNKNOWN)
        self.assertFalse(capability_allows(record, write=True))
    def test_read_only_allows_read_but_not_write(self):
        record = CapabilityRecord(Capability.REPOSITORY_READ, SupportState.READ_ONLY)
        self.assertTrue(capability_allows(record))
        self.assertFalse(capability_allows(record, write=True))
    def test_native_and_emulated_are_explicitly_allowed(self):
        for state in (SupportState.NATIVE, SupportState.EMULATED):
            self.assertTrue(capability_allows(CapabilityRecord(Capability.REF_WRITE, state), write=True))
    def test_result_envelope_invariants(self):
        with self.assertRaises(ValueError): OperationResult(ok=False)
        with self.assertRaises(ValueError): OperationResult(ok=True, error=ErrorEnvelope("bad", "bad"))
    def test_instance_requires_https_and_exact_allowlist(self):
        self.assertEqual(validate_instance_url("https://forge.example/", {"forge.example"}), "https://forge.example")
        for url in ("http://forge.example", "https://user:secret@forge.example",
                    "https://forge.example/api", "https://forge.example?token=x",
                    "https://untrusted.example"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_instance_url(url, {"forge.example"})
    def test_nonstandard_port_must_be_allowlisted(self):
        self.assertEqual(validate_instance_url("https://forge.example:8443", {"forge.example:8443"}),
                         "https://forge.example:8443")
        with self.assertRaises(ValueError):
            validate_instance_url("https://forge.example:8443", {"forge.example"})
    def test_api_target_must_be_same_https_origin(self):
        origin = "https://forge.example"
        self.assertEqual(validate_api_target(origin, "https://forge.example/api/v1/repos"),
                         "https://forge.example/api/v1/repos")
        for target in ("http://forge.example/api", "https://attacker.example/collect",
                       "https://user:secret@forge.example/api"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                validate_api_target(origin, target)
    def test_redirect_is_same_origin_only(self):
        self.assertEqual(validate_redirect("https://forge.example", "https://forge.example/api"),
                         "https://forge.example/api")
        with self.assertRaises(ValueError):
            validate_redirect("https://forge.example", "https://other.example/api")
    def test_url_redaction_removes_credentials_query_and_fragment(self):
        self.assertEqual(redact_url("https://token:secret@forge.example/path?access_token=secret#frag"),
                         "https://forge.example/path")
    def test_ambiguous_mutation_signal_is_preserved(self):
        error = ErrorEnvelope("provider_timeout", "request outcome unknown", ambiguous=True,
                              correlation_id="req-123")
        self.assertTrue(error.ambiguous)
        self.assertFalse(error.retryable)

if __name__ == "__main__":
    unittest.main()
