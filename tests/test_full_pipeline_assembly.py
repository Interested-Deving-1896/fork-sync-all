import json
import tempfile
import unittest
from pathlib import Path
from scripts.full_pipeline_assembly import AssemblyError, assemble, load_manifest

class FullPipelineAssemblyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        (self.root/".github/workflows").mkdir(parents=True)
        (self.root/"config").mkdir()
        (self.root/"out").mkdir()
        self.manifest_path=self.root/"config/manifest.json"
        self.manifest={"schema_version":1,"engine_id":"agnostic-full-pipeline-assembly",
          "workflow_root":".github/workflows","require_complete_inventory":True,
          "require_immutable_external_uses":True,
          "groups":[{"id":"sample","description":"fixture","include_all":False,"members":[".github/workflows/a.yml"]}],
          "safety":{"default_mode":"offline-dry-run","network":False,"workflow_dispatch":False,
            "provider_writes":False,"branch_push":False,"pull_request_creation":False,
            "merge":False,"mirror_propagation":False,
            "authorization_authority":"FSA Global Authorization Gate #1011"}}
        self.write_manifest()
        self.write(".github/workflows/a.yml","name: A\non:\n  workflow_dispatch:\n    inputs: {}\n")
        self.write(".github/workflows/b.yml","name: B\non:\n  push:\n    branches: [main]\n")
    def tearDown(self): self.tmp.cleanup()
    def write(self,rel,content):
        p=self.root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content,encoding="utf-8")
    def write_manifest(self): self.manifest_path.write_text(json.dumps(self.manifest),encoding="utf-8")
    def run_assembly(self): return assemble(self.root,self.manifest_path,"sample","a"*40,self.root/"out")
    def test_deterministic_bundle_contains_selected_source(self):
        one=self.run_assembly();two=self.run_assembly()
        self.assertEqual(one["result"]["assembly_sha256"],two["result"]["assembly_sha256"])
        self.assertEqual(one["result"]["status"],"verified")
        self.assertTrue((Path(one["bundle"])/"sources/.github/workflows/a.yml").is_file())
        self.assertFalse((Path(one["bundle"])/"sources/.github/workflows/b.yml").exists())
        self.assertEqual(one["result"]["assembly_branch"]["base_ref"],"main")
        self.assertFalse(one["result"]["assembly_branch"]["created"])
        self.assertFalse(one["result"]["assembly_branch"]["merge_authorized"])
    def test_individual_workflow_assembly_plans_its_own_branch(self):
        result=assemble(self.root,self.manifest_path,None,"c"*40,self.root/"out",workflow_path=".github/workflows/a.yml")
        self.assertEqual(result["result"]["status"],"verified")
        self.assertEqual(result["result"]["dependency_closure_count"],1)
        self.assertEqual(result["result"]["assembly_branch"]["name"],"assembly/workflow/workflow-a-"+"c"*12)
        self.assertFalse(result["result"]["assembly_branch"]["pushed"])
    def test_include_all_selects_complete_inventory(self):
        self.manifest["groups"].append({"id":"all","description":"all","include_all":True,"members":[]});self.write_manifest()
        result=assemble(self.root,self.manifest_path,"all","b"*40,self.root/"out")
        self.assertEqual(result["result"]["dependency_closure_count"],2)
    def test_missing_declared_member_blocks(self):
        self.manifest["groups"][0]["members"].append(".github/workflows/missing.yml");self.write_manifest()
        self.assertEqual(self.run_assembly()["result"]["status"],"blocked")
    def test_missing_local_reusable_workflow_blocks(self):
        self.write(".github/workflows/a.yml","jobs:\n  call:\n    uses: ./.github/workflows/nope.yml\n")
        self.assertEqual(self.run_assembly()["result"]["status"],"blocked")
    def test_local_reusable_workflow_is_added_to_closure(self):
        self.write(".github/workflows/a.yml","jobs:\n  call:\n    uses: ./.github/workflows/b.yml\n")
        result=self.run_assembly()
        self.assertEqual(result["result"]["status"],"verified")
        self.assertEqual(result["result"]["dependency_closure_count"],2)
    def test_mutable_external_action_blocks(self):
        self.write(".github/workflows/a.yml","jobs:\n  test:\n    steps:\n      - uses: actions/checkout@v4\n")
        self.assertEqual(self.run_assembly()["result"]["status"],"blocked")
    def test_sha_pinned_external_action_is_recorded(self):
        self.write(".github/workflows/a.yml","jobs:\n  test:\n    steps:\n      - uses: actions/checkout@0123456789abcdef0123456789abcdef01234567\n")
        result=self.run_assembly()
        self.assertEqual(result["result"]["status"],"verified")
        self.assertTrue(result["result"]["external_dependencies"][0]["immutable"])
    def test_manifest_cannot_enable_writer(self):
        self.manifest["safety"]["provider_writes"]=True;self.write_manifest()
        with self.assertRaises(AssemblyError): load_manifest(self.manifest_path)
    def test_symlink_workflow_directory_marks_inventory_incomplete(self):
        target=self.root/"outside"
        target.mkdir()
        (target/"hidden.yml").write_text("name: hidden\n",encoding="utf-8")
        (self.root/".github/workflows/linked").symlink_to(target,target_is_directory=True)
        result=self.run_assembly()
        self.assertEqual(result["result"]["status"],"blocked")
        self.assertFalse(result["result"]["inventory_complete"])
    def test_source_revision_must_be_full_commit_sha(self):
        with self.assertRaises(AssemblyError):
            assemble(self.root,self.manifest_path,"sample","main",self.root/"out")
    def test_path_traversal_rejected(self):
        self.manifest["groups"][0]["members"]=["../secret.yml"];self.write_manifest()
        with self.assertRaises(AssemblyError): load_manifest(self.manifest_path)

if __name__=="__main__": unittest.main()
