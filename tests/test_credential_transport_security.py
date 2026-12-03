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

    def test_telemetry_token_is_not_a_python_argument(self):
        source = (ROOT / "scripts/pipeline-telemetry.sh").read_text(encoding="utf-8")
        self.assertIn('RECENT_RUNS=$(GH_TOKEN="$GH_TOKEN" python3 - "$REPO" "$API" "$WINDOW_START"', source)
        self.assertIn('token = os.environ.get("GH_TOKEN", "")', source)
        self.assertNotIn('python3 - "$REPO" "$API" "$GH_TOKEN"', source)


if __name__ == "__main__":
    unittest.main()
