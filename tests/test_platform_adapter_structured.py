import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STRUCTURED_TEST = ROOT / "scripts/tests/test-platform-adapter-structured.sh"


def test_platform_adapter_structured_transport_contract() -> None:
    result = subprocess.run(
        ["bash", str(STRUCTURED_TEST)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "platform-adapter structured transport: ok" in result.stdout
