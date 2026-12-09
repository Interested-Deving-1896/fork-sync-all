import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEST_SCRIPT = ROOT / "scripts/tests/test-platform-adapter-object-format.sh"


def test_platform_adapter_git_object_format_contract() -> None:
    result = subprocess.run(
        ["bash", str(TEST_SCRIPT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "platform-adapter Git object-format contract: ok" in result.stdout
