"""Exercise the Jellyfin deploy helper without a live server."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


HELPER = Path(__file__).resolve().parents[1] / "scripts/lib/jellyfin-setup.sh"
HARNESS = r'''
set -Eeuo pipefail
docker() {
  printf '%s\n' "$*" >> "$ROOT_DIR/actions"
  case "$*" in
    'compose up -d') [[ "$SCENARIO" != fail_start ]] ;;
  esac
}
curl() {
  printf '%s\n' "$*" >> "$ROOT_DIR/http"
  [[ "$SCENARIO" != fail_http ]]
}
sleep() { :; }
source "$HELPER"
seed_jellyfin_encoding
start_media_stack
wait_for_jellyfin
'''
CODECS = ["h264", "hevc", "mpeg2video", "vc1", "vp8", "vp9", "av1"]


class JellyfinSetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / "config with spaces"
        self.encoding = self.config / "jellyfin/config/encoding.xml"

    def deploy(self, scenario="success"):
        for log in ("actions", "http"):
            (self.root / log).unlink(missing_ok=True)
        env = dict(os.environ, ROOT_DIR=str(self.root), CONFIG_ROOT=str(self.config),
                   JELLYFIN_PORT="18096", HELPER=str(HELPER), SCENARIO=scenario)
        result = subprocess.run(["bash", "-c", HARNESS], env=env,
                                capture_output=True, text=True)
        actions = (self.root / "actions").read_text().splitlines()
        return result, actions

    def test_first_install_enables_quick_sync(self):
        result, _ = self.deploy()
        self.assertEqual(result.returncode, 0, result.stderr)
        seeded = self.encoding.read_text()
        self.assertIn("<HardwareAccelerationType>qsv</HardwareAccelerationType>", seeded)
        self.assertIn("<EnableTonemapping>true</EnableTonemapping>", seeded)
        self.assertIn("<EnableVppTonemapping>true</EnableVppTonemapping>", seeded)
        decoding = seeded.split("<HardwareDecodingCodecs>")[1].split("</HardwareDecodingCodecs>")[0]
        self.assertEqual(decoding.replace("<string>", " ").replace("</string>", " ").split(), CODECS)

    def test_existing_encoding_file_is_left_byte_for_byte(self):
        for content in ("<EncodingOptions><HardwareAccelerationType>none"
                        "</HardwareAccelerationType></EncodingOptions>", ""):
            with self.subTest(content=content):
                self.encoding.parent.mkdir(parents=True, exist_ok=True)
                self.encoding.write_text(content)
                result, _ = self.deploy()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.encoding.read_text(), content)

    def test_no_container_is_ever_stopped_or_removed(self):
        for scenario in ("success", "fail_start", "fail_http"):
            with self.subTest(scenario=scenario):
                _, actions = self.deploy(scenario)
                for action in actions:
                    self.assertNotRegex(action, r"\b(stop|rm|down|kill)\b")

    def test_previous_emby_releases_the_ports_before_jellyfin_starts(self):
        _, actions = self.deploy()
        self.assertLess(actions.index("compose up -d emby"), actions.index("compose up -d"))

    def test_success_waits_for_the_health_endpoint(self):
        result, _ = self.deploy()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("http://127.0.0.1:18096/health", (self.root / "http").read_text())

    def test_unanswered_health_check_fails_with_the_jellyfin_logs(self):
        result, actions = self.deploy("fail_http")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len((self.root / "http").read_text().splitlines()), 36)
        self.assertIn("compose logs --tail=50 jellyfin", actions)
        self.assertIn("Jellyfin não respondeu", result.stderr)

    def test_failed_start_is_reported_without_waiting(self):
        result, _ = self.deploy("fail_start")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "http").exists())


if __name__ == "__main__":
    unittest.main()
