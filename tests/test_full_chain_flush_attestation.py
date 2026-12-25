import importlib.util
import unittest
from pathlib import Path
SCRIPT = Path(__file__).parents[1] / "scripts" / "full_chain_flush_attestation.py"
SPEC = importlib.util.spec_from_file_location("flush_attestation", SCRIPT)
module = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(module)
def needs():
    value = {name: {"result":"success"} for name in module.REQUIRED_PHASES}
    value["finalize"] = {"result":"success"}
    return value
META={"run_id":"123","run_attempt":"1","execution_mode":"live","repository":"Interested-Deving-1896/fork-sync-all","source_revision":"a"*40}
class FullChainFlushAttestationTests(unittest.TestCase):
    def test_all_successful_phases_emit_complete_attestation(self):
        a=module.build_attestation(needs(),META)
        self.assertEqual("success",a["conclusion"])
        self.assertTrue(a["phase_inventory_complete"])
        self.assertEqual("success",a["phase_results"]["finalize"])
        self.assertEqual(META["source_revision"],a["source_revision"])
    def test_missing_phase_blocks_complete_inventory(self):
        n=needs(); del n["mirror_phase"]
        a=module.build_attestation(n,META)
        self.assertEqual("failure",a["conclusion"])
        self.assertFalse(a["phase_inventory_complete"])
    def test_failed_phase_blocks_complete_inventory(self):
        n=needs(); n["gitlab_mirror_phase"]["result"]="failure"
        a=module.build_attestation(n,META)
        self.assertFalse(a["phase_inventory_complete"])
    def test_attestation_is_bound_to_repository(self):
        a=module.build_attestation(needs(),META)
        self.assertEqual("https://github.com/"+META["repository"],a["repository"]["canonical_url"])
if __name__=="__main__": unittest.main()
