"""Static security contract tests for root FSA credential transport."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CredentialTransportTests(unittest.TestCase):
    def test_osp_secret_setup_does_not_put_values_in_process_arguments(self):
        source = (ROOT / "scripts/setup-osp-mirrors.sh").read_text(encoding="utf-8")
        self.assertIn(r'AUTH_HEADER="@${AUTH_FILE}"', source)
        self.assertIn('chmod 600 "$AUTH_FILE"', source)
        self.assertIn("3< <(printf '%s' \"$GH_TOKEN\") 4< <(printf '%s' \"$secret_value\")", source)
        self.assertIn('set_secret "$osp_repo" "MIRROR_TOKEN" "$MIRROR_TOKEN"', source)
        self.assertNotIn('set_secret "$osp_repo" "MIRROR_TOKEN" "$GH_TOKEN"', source)
        self.assertIn('[[ "$MIRROR_TOKEN" == "$GH_TOKEN" ]]', source)
        self.assertNotIn('python3 - "$GH_TOKEN"', source)
        self.assertNotIn('"$secret_value" <<', source)
        self.assertNotIn("credential.helper store", source)
        self.assertNotIn("~/.git-credentials", source)
        self.assertIn('GIT_ASKPASS="$askpass"', source)
        self.assertIn("GIT_TERMINAL_PROMPT=0", source)
        self.assertIn("trap 'rm -f -- \"$askpass\"' EXIT", source)

    def test_setup_workflow_supplies_a_separate_mirror_credential(self):
        workflow = (ROOT / ".github/workflows/setup-osp-mirrors.yml").read_text(encoding="utf-8")
        self.assertIn("GH_TOKEN: ${{ secrets.SYNC_TOKEN }}", workflow)
        self.assertIn("MIRROR_TOKEN: ${{ secrets.MIRROR_TOKEN }}", workflow)

    def test_script_rejects_missing_or_reused_mirror_credential_before_api_work(self):
        import os
        import subprocess
        script = ROOT / "scripts/setup-osp-mirrors.sh"
        base = dict(os.environ)
        base.update({"GH_TOKEN": "DUMMY_ADMIN_TOKEN", "UPSTREAM_OWNER": "example", "OSP_ORG": "example-osp", "OOC_ORG": "example-ooc", "DRY_RUN": "false"})
        missing = dict(base)
        missing.pop("MIRROR_TOKEN", None)
        result = subprocess.run(["bash", str(script)], env=missing, text=True, capture_output=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("MIRROR_TOKEN", result.stderr)
        reused = dict(base)
        reused["MIRROR_TOKEN"] = reused["GH_TOKEN"]
        result = subprocess.run(["bash", str(script)], env=reused, text=True, capture_output=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must be different", result.stderr)
    def test_telemetry_token_is_not_a_python_argument(self):
        source = (ROOT / "scripts/pipeline-telemetry.sh").read_text(encoding="utf-8")
        self.assertIn('RECENT_RUNS=$(GH_TOKEN="$GH_TOKEN" python3 - "$REPO" "$API" "$WINDOW_START"', source)
        self.assertIn('token = os.environ.get("GH_TOKEN", "")', source)
        self.assertNotIn('python3 - "$REPO" "$API" "$GH_TOKEN"', source)


if __name__ == "__main__":
    unittest.main()
