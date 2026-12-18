#!/usr/bin/env python3
"""Offline regression tests for the #1011 writer fail-closed boundary."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = (
    "scripts/sync-fsa-forks.sh",
    "scripts/upstream-prs.sh",
    "scripts/upstream-commits.sh",
    "scripts/rebase-prs.sh",
    "scripts/pre-flush-prep.sh",
)

class WriterGateTests(unittest.TestCase):
    def test_each_writer_has_default_deny_gate(self):
        for relative in SCRIPTS:
            with self.subTest(script=relative):
                content = (ROOT / relative).read_text()
                gate = 'FSA_WRITER_AUTOMATION_ENABLED:-false'
                self.assertIn(gate, content)
                self.assertIn('!= "true"', content)
                self.assertIn('[writer-gate] blocked', content)

    def test_gate_precedes_credential_validation(self):
        for relative in SCRIPTS:
            with self.subTest(script=relative):
                content = (ROOT / relative).read_text()
                gate_pos = content.index('[writer-gate] blocked')
                credential_positions = [
                    pos for token in ('GH_TOKEN is required', 'SYNC_TOKEN is required',
                                      'GITLAB_TOKEN is required')
                    if (pos := content.find(token)) >= 0
                ]
                if credential_positions:
                    self.assertLess(gate_pos, min(credential_positions))

    def test_missing_or_false_flag_is_not_write_authorization(self):
        gate = 'FSA_WRITER_AUTOMATION_ENABLED:-false'
        self.assertIn(gate, (ROOT / SCRIPTS[0]).read_text())

if __name__ == "__main__":
    unittest.main()
