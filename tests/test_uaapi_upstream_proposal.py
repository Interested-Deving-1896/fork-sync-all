import importlib.util
import json
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "scripts" / "propose-uaapi-upstream.py"
SPEC = importlib.util.spec_from_file_location("propose_uaapi_upstream", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def git(root, *args):
    import subprocess
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def test_disjoint_consumer_change_is_safe_to_propose(tmp_path):
    upstream = tmp_path / "upstream"
    consumer = tmp_path / "consumer"
    upstream.mkdir()
    git(upstream, "init")
    git(upstream, "config", "user.email", "test@example.invalid")
    git(upstream, "config", "user.name", "Test")
    (upstream / "adapters").mkdir()
    (upstream / "adapters" / "a.sh").write_text("echo a\n")
    (upstream / "adapters" / "b.sh").write_text("echo b\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-m", "base")
    pin = __import__("subprocess").check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()

    import shutil
    shutil.copytree(upstream, consumer, ignore=shutil.ignore_patterns(".git"))
    (consumer / "adapters" / "a.sh").write_text("echo consumer-change\n")
    (upstream / "adapters" / "b.sh").write_text("echo upstream-change\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-m", "upstream change")

    manifest = {"shared_upstream_directories": ["adapters"], "shared_upstream_files": []}
    plan = MODULE.build_plan(consumer, upstream, pin, "HEAD", manifest)
    assert plan["changed"] == ["adapters/a.sh"]
    assert plan["conflicts"] == []
    assert plan["safe_to_propose"] is True


def test_same_path_changes_are_reported_as_conflicts(tmp_path):
    upstream = tmp_path / "upstream"
    consumer = tmp_path / "consumer"
    upstream.mkdir()
    git(upstream, "init")
    git(upstream, "config", "user.email", "test@example.invalid")
    git(upstream, "config", "user.name", "Test")
    (upstream / "adapters").mkdir()
    (upstream / "adapters" / "a.sh").write_text("echo base\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-m", "base")
    pin = __import__("subprocess").check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()

    import shutil
    shutil.copytree(upstream, consumer, ignore=shutil.ignore_patterns(".git"))
    (consumer / "adapters" / "a.sh").write_text("echo consumer-change\n")
    (upstream / "adapters" / "a.sh").write_text("echo upstream-change\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-m", "upstream change")

    manifest = {"shared_upstream_directories": ["adapters"], "shared_upstream_files": []}
    plan = MODULE.build_plan(consumer, upstream, pin, "HEAD", manifest)
    assert plan["changed"] == ["adapters/a.sh"]
    assert plan["conflicts"] == ["adapters/a.sh"]
    assert plan["safe_to_propose"] is False
