import tempfile, subprocess, unittest
from pathlib import Path
from scripts.agnostic_checkout import inspect_checkout, CheckoutError
from scripts.agnostic_manifest import validate_manifest, compare_manifests, ManifestError
from scripts.agnostic_enhancement import evaluate_enhancements, EnhancementError
from scripts.agnostic_component import validate_components, ComponentError

class CheckoutTests(unittest.TestCase):
    def test_exact_head_is_verified_without_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); repo=root/"repo"; repo.mkdir()
            subprocess.run(["git","init",str(repo)],check=True,capture_output=True)
            subprocess.run(["git","-C",str(repo),"config","user.email","test@example.invalid"],check=True)
            subprocess.run(["git","-C",str(repo),"config","user.name","Test"],check=True)
            (repo/"x").write_text("x")
            subprocess.run(["git","-C",str(repo),"add","x"],check=True)
            subprocess.run(["git","-C",str(repo),"commit","-m","fixture"],check=True,capture_output=True)
            sha=subprocess.run(["git","-C",str(repo),"rev-parse","HEAD"],check=True,capture_output=True,text=True).stdout.strip()
            report=inspect_checkout(root,"repo",sha)
            self.assertEqual(report["verified_revision"],sha)
            self.assertFalse(report["effects"]["git_mutation"])
            with self.assertRaises(CheckoutError): inspect_checkout(root,"repo","a"*40)
    def test_absolute_path_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(CheckoutError): inspect_checkout(Path(d),d,"a"*40)

class ManifestTests(unittest.TestCase):
    def setUp(self): self.doc={"schema_id":"org.fsa.test","schema_version":"1.0.0","manifest_id":"m1","kind":"engine","entries":[{"id":"a"}]}
    def test_validation_and_stable_digest(self):
        self.assertEqual(validate_manifest(self.doc)["canonical_sha256"],validate_manifest(self.doc)["canonical_sha256"])
    def test_duplicate_ids_rejected(self):
        bad={**self.doc,"entries":[{"id":"a"},{"id":"a"}]}
        with self.assertRaises(ManifestError): validate_manifest(bad)
    def test_diff_is_deterministic(self):
        other={**self.doc,"entries":[{"id":"b"}]}
        self.assertEqual(compare_manifests(self.doc,other)["added"],["b"])

class EnhancementTests(unittest.TestCase):
    def test_proposal_requires_evidence_and_blockers(self):
        r=evaluate_enhancements({"schema_version":"1.0.0","enhancements":[
          {"id":"a","title":"A","risk":"low"},{"id":"b","title":"B","risk":"high","evidence":["test:1"],"blockers":["gate"]}]})
        self.assertEqual([x["status"] for x in r["enhancements"]],["needs_evidence","blocked"])
        self.assertFalse(r["effects"]["source_changes"])
    def test_duplicate_ids_rejected(self):
        with self.assertRaises(EnhancementError):
            evaluate_enhancements({"schema_version":"1.0.0","enhancements":[{"id":"x","title":"x","risk":"low"},{"id":"x","title":"y","risk":"low"}]})

class ComponentTests(unittest.TestCase):
    def test_dependency_order_and_pin_validation(self):
        sha="a"*40
        r=validate_components({"schema_version":"1.0.0","components":[
          {"id":"b","repository":"o/b","revision":sha,"depends_on":["a"]},
          {"id":"a","repository":"o/a","revision":sha}]})
        self.assertEqual(r["order"],["a","b"])
        self.assertFalse(r["fetch"])
    def test_cycles_and_mutable_refs_rejected(self):
        sha="a"*40
        with self.assertRaises(ComponentError): validate_components({"schema_version":"1.0.0","components":[
          {"id":"a","repository":"o/a","revision":sha,"depends_on":["b"]},
          {"id":"b","repository":"o/b","revision":sha,"depends_on":["a"]}]})
        with self.assertRaises(ComponentError): validate_components({"schema_version":"1.0.0","components":[
          {"id":"a","repository":"o/a","revision":"main"}]})

if __name__=="__main__": unittest.main()
