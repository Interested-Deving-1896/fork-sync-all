import json
import tempfile
import unittest
from pathlib import Path
from scripts.agnostic_integration_harness import IntegrationError, run_integration, validate_integration

SHA="b"*40

class IntegrationHarnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.component={"id":"uaapi","repository":"owner/uaapi","revision":SHA}
        self.harness={"schema_id":"org.fsa.agnostic-harness","schema_version":"1.0.0",
          "harness_id":"uaapi-contract","component":{"repository":"owner/uaapi","revision":SHA},
          "workspace":".","steps":[{"id":"smoke","argv":["python3","-c","print('ok')"]}]}
        (self.root/"uaapi.json").write_text(json.dumps(self.harness))
        self.spec={"schema_id":"org.fsa.agnostic-integration-harness","schema_version":"1.0.0",
          "components":[self.component],
          "harnesses":[{"id":"uaapi-contract","component_id":"uaapi","manifest":"uaapi.json"}]}
    def tearDown(self): self.tmp.cleanup()

    def test_plan_is_default_and_pins_are_reported(self):
        report=run_integration(self.spec,self.root)
        self.assertEqual(report["mode"],"plan")
        self.assertEqual(report["results"][0]["component_revision"],SHA)
        self.assertFalse(report["execution"]["network_fetch"])

    def test_executes_component_harness(self):
        report=run_integration(self.spec,self.root,execute=True)
        self.assertEqual(report["summary"]["passed"],1)

    def test_mismatched_component_pin_fails(self):
        bad=json.loads(json.dumps(self.harness)); bad["component"]["revision"]="c"*40
        (self.root/"uaapi.json").write_text(json.dumps(bad))
        report=run_integration(self.spec,self.root,execute=True)
        self.assertEqual(report["summary"]["failed"],1)

    def test_dependency_order_is_enforced(self):
        bad=json.loads(json.dumps(self.spec))
        bad["harnesses"]=[{"id":"first","component_id":"uaapi","manifest":"uaapi.json","depends_on":["later"]}]
        with self.assertRaises(IntegrationError): validate_integration(bad)

    def test_component_revision_must_be_immutable(self):
        bad=json.loads(json.dumps(self.spec)); bad["components"][0]["revision"]="main"
        with self.assertRaises(IntegrationError): validate_integration(bad)

if __name__=="__main__": unittest.main()
