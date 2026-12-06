import unittest

from fsa.addendum_amendments import create_change, transition_change


class AddendumAmendmentsTests(unittest.TestCase):
    def make(self, **kwargs):
        values = dict(change_id="chg-1", change_type="amendment",
                      source_id="policy/1011", source_revision="abc123",
                      original_text="line one\nline two\n",
                      proposed_text="line one revised\nline two\n",
                      reason="clarify scope", author="owner",
                      affected_sections=["scope"])
        values.update(kwargs)
        return create_change(**values)

    def test_amendment_is_proposal_not_source_mutation(self):
        record = self.make()
        self.assertEqual(record["state"], "proposed")
        self.assertEqual(record["authorization"], "not_evaluated")
        self.assertEqual(record["source_mutation"], "none")
        self.assertIn("-line one", record["diff"])
        self.assertEqual(record["proposal"]["result_sha256"], record["proposal"]["sha256"])

    def test_addendum_appends_without_removing_original_content(self):
        record = self.make(change_type="addendum", proposed_text="Supplemental note")
        self.assertEqual(record["change_type"], "addendum")
        self.assertEqual(record["source"]["revision"], "abc123")
        self.assertNotIn("-line one", record["diff"])
        self.assertIn("+Supplemental note", record["diff"])

    def test_conflict_detection_reads_records_created_by_this_module(self):
        first = self.make()
        second = self.make(change_id="chg-2", prior_records=[first])
        self.assertEqual(second["conflicts_with"], ["chg-1"])

    def test_conflict_detection_is_source_revision_and_section_scoped(self):
        prior = [{"change_id":"other","source_id":"policy/1011",
                  "source_revision":"abc123","state":"in_review",
                  "affected_sections":["scope"]}]
        self.assertEqual(self.make(prior_records=prior)["conflicts_with"], ["other"])

    def test_history_is_append_only_on_transition(self):
        record = self.make()
        updated = transition_change(record, new_state="in_review",
                                    actor="reviewer", evidence_ref="review:42")
        self.assertEqual(record["state"], "proposed")
        self.assertEqual(len(record["history"]), 1)
        self.assertEqual(updated["state"], "in_review")
        self.assertEqual(len(updated["history"]), 2)

    def test_invalid_transition_and_missing_evidence_rejected(self):
        with self.assertRaises(ValueError):
            transition_change(self.make(), new_state="adopted",
                              actor="reviewer", evidence_ref="review:42")
        with self.assertRaises(ValueError):
            transition_change(self.make(), new_state="in_review",
                              actor="reviewer", evidence_ref="")

    def test_empty_or_unidentified_changes_rejected(self):
        with self.assertRaises(ValueError):
            self.make(proposed_text="")
        with self.assertRaises(ValueError):
            self.make(source_revision="")


if __name__ == "__main__":
    unittest.main()
