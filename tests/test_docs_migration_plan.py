"""Tests for the read-only documentation migration planner."""
import json
from conftest import run_validator
def manifest(files=None):
    return {"schema_version":"1.0","migration_id":"docs-demo-001","source_revision":"b"*40,"files":files or ["README.md"],"mappings":[{"from":"old-owner/old-repo","to":"new-owner/new-repo","classification":"canonical_repository_url"}]}
def run_plan(tmp_path,root,data):
    path=tmp_path/"manifest.json"; path.write_text(json.dumps(data)); return run_validator("docs-migration-plan.py",str(path),"--root",str(root))
def test_plans_exact_reference_replacement_without_writing(tmp_path):
    root=tmp_path/"repo"; root.mkdir(); readme=root/"README.md"; original="See https://github.com/old-owner/old-repo for details.\n"; readme.write_text(original)
    code,output=run_plan(tmp_path,root,manifest()); assert code==0
    plan=json.loads(output); assert plan["files_changed"]==1 and plan["files"][0]["change_count"]==1
    assert readme.read_text()==original and plan["preservation"]["writes_performed"]==0
def test_preserves_fenced_code_blocks(tmp_path):
    root=tmp_path/"repo"; root.mkdir(); (root/"README.md").write_text("Outside old-owner/old-repo\n\n```bash\ngit clone old-owner/old-repo\n```\n")
    code,output=run_plan(tmp_path,root,manifest()); assert code==0
    assert json.loads(output)["files"][0]["change_count"]==1
def test_rejects_parent_traversal_path(tmp_path):
    root=tmp_path/"repo"; root.mkdir(); code,output=run_plan(tmp_path,root,manifest(["../README.md"]))
    assert code==1 and "unsafe file path" in output
def test_reports_missing_file_as_blocker(tmp_path):
    root=tmp_path/"repo"; root.mkdir(); code,output=run_plan(tmp_path,root,manifest())
    assert code==0 and json.loads(output)["blockers"]==["README.md: missing file or path escapes declared root"]
def test_rejects_unsupported_file_type(tmp_path):
    root=tmp_path/"repo"; root.mkdir(); code,output=run_plan(tmp_path,root,manifest(["archive.zip"]))
    assert code==1 and "unsupported documentation file type" in output
def test_rejects_duplicate_mapping_source(tmp_path):
    root=tmp_path/"repo"; root.mkdir(); data=manifest(); data["mappings"].append(data["mappings"][0]); code,output=run_plan(tmp_path,root,data)
    assert code==1 and "duplicate mapping source" in output


def test_long_fence_requires_matching_closer(tmp_path):
    root=tmp_path/"repo"; root.mkdir()
    (root/"README.md").write_text("old-owner/old-repo\n\n````python\nold-owner/old-repo\n```\nold-owner/old-repo\n````\nold-owner/old-repo\n")
    code,output=run_plan(tmp_path,root,manifest()); assert code==0
    plan=json.loads(output)
    assert plan["files"][0]["change_count"]==2

def test_tilde_fence_is_preserved_until_matching_closer(tmp_path):
    root=tmp_path/"repo"; root.mkdir()
    (root/"README.md").write_text("~~~text\nold-owner/old-repo\n```\nold-owner/old-repo\n~~~~\nold-owner/old-repo\n")
    code,output=run_plan(tmp_path,root,manifest()); assert code==0
    assert json.loads(output)["files"][0]["change_count"]==1

def test_unclosed_fence_preserves_remaining_content(tmp_path):
    root=tmp_path/"repo"; root.mkdir()
    (root/"README.md").write_text("old-owner/old-repo\n\n```sh\nold-owner/old-repo\n")
    code,output=run_plan(tmp_path,root,manifest()); assert code==0
    assert json.loads(output)["files"][0]["change_count"]==1

def test_four_space_indented_code_is_not_a_fence_delimiter(tmp_path):
    root=tmp_path/"repo"; root.mkdir()
    (root/"README.md").write_text("    old-owner/old-repo\n")
    code,output=run_plan(tmp_path,root,manifest()); assert code==0
    assert json.loads(output)["files"][0]["change_count"]==1


def test_validates_relative_markdown_links_without_writing(tmp_path):
    root=tmp_path/"repo"; root.mkdir()
    (root/"guide.md").write_text("# Guide\\n")
    readme=root/"README.md"; original="[Guide](guide.md)\\n"
    readme.write_text(original)
    code,output=run_plan(tmp_path,root,manifest())
    assert code==0
    plan=json.loads(output)
    assert plan["local_links_checked"]==1
    assert plan["local_links"][0]["exists"] is True
    assert readme.read_text()==original


def test_reports_broken_relative_markdown_link(tmp_path):
    root=tmp_path/"repo"; root.mkdir()
    (root/"README.md").write_text("[Missing](docs/not-found.md)\\n")
    code,output=run_plan(tmp_path,root,manifest())
    assert code==0
    plan=json.loads(output)
    assert plan["local_links_checked"]==1
    assert plan["local_links"][0]["exists"] is False
    assert "unresolved local link target" in plan["blockers"][0]


def test_validates_html_asset_paths_and_ignores_external_links(tmp_path):
    root=tmp_path/"repo"; root.mkdir()
    (root/"image.png").write_bytes(b"fixture")
    (root/"README.md").write_text('<img src="image.png"><a href="https://example.com">External</a>\\n')
    code,output=run_plan(tmp_path,root,manifest())
    assert code==0
    plan=json.loads(output)
    assert plan["local_links_checked"]==1
    assert plan["local_links"][0]["target"]=="image.png"
    assert plan["local_links"][0]["exists"] is True



def test_validates_markdown_heading_and_explicit_anchors(tmp_path):
    root=tmp_path/"repo"; root.mkdir()
    (root/"guide.md").write_text("# Setup Guide\n\n## Advanced Topics {#advanced}\n")
    (root/"README.md").write_text("[Guide](guide.md#setup-guide) [Advanced](guide.md#advanced)\n")
    code,output=run_plan(tmp_path,root,manifest())
    assert code==0
    plan=json.loads(output)
    assert plan["anchors_checked"]==2
    assert all(item["anchor_exists"] for item in plan["local_links"])
    assert plan["blockers"]==[]


def test_reports_broken_markdown_anchor(tmp_path):
    root=tmp_path/"repo"; root.mkdir()
    (root/"guide.md").write_text("# Existing Section\n")
    (root/"README.md").write_text("[Broken](guide.md#missing-section)\n")
    code,output=run_plan(tmp_path,root,manifest())
    assert code==0
    plan=json.loads(output)
    assert plan["local_links"][0]["exists"] is True
    assert plan["local_links"][0]["anchor_exists"] is False
    assert any("unresolved local link anchor" in item for item in plan["blockers"])


def test_checks_reference_style_markdown_link_definitions(tmp_path):
    root=tmp_path/"repo"; root.mkdir()
    (root/"guide.md").write_text("# Guide\n")
    (root/"README.md").write_text("[guide]: guide.md#guide\n\nRead the [guide] for details.\n")
    code,output=run_plan(tmp_path,root,manifest())
    assert code==0
    plan=json.loads(output)
    assert plan["local_links_checked"]==1
    assert plan["local_links"][0]["exists"] is True
    assert plan["local_links"][0]["anchor_exists"] is True
    assert plan["blockers"]==[]


def test_ignores_links_and_headings_inside_fenced_code(tmp_path):
    root=tmp_path/"repo"; root.mkdir()
    (root/"README.md").write_text("# Real Heading\n\n~~~markdown\n# Fake Heading\n[Missing](does-not-exist.md#fake-heading)\n~~~\n")
    code,output=run_plan(tmp_path,root,manifest())
    assert code==0
    plan=json.loads(output)
    assert plan["local_links_checked"]==0
    assert plan["anchors_checked"]==0
    assert plan["blockers"]==[]
