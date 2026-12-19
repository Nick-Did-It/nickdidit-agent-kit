import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import redteam_local


class RedTeamLocalTests(unittest.TestCase):
    def test_collect_bundle_filters_secrets_symlinks_and_blocked_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "sample-repo"
            root.mkdir()
            (root / "app.py").write_text("def score(x):\n    return x + 1\n", encoding="utf-8")
            (root / ".env").write_text("PORT=3000\n", encoding="utf-8")
            (root / "my_secret_config.json").write_text('{"x": 1}\n', encoding="utf-8")
            (root / "binary.py").write_bytes(b"\x00\x01\x02not text")
            # Build synthetic key dynamically so no literal secret token appears in source.
            fake_key = "sk-" + ("A1b2C3d4" * 3)
            (root / "leaked.py").write_text(f'API_KEY = "{fake_key}"\n', encoding="utf-8")

            outside = Path(tmp) / "outside.txt"
            outside.write_text("outside data\n", encoding="utf-8")
            os.symlink(outside, root / "escape.py")

            bundle = redteam_local.collect_repo_bundle(root, max_file_bytes=10_000, max_bundle_bytes=50_000)
            included_paths = [item["path"] for item in bundle["included"]]
            self.assertEqual(included_paths, ["app.py"])
            self.assertEqual(len(bundle["secret_hits"]), 1)
            self.assertEqual(bundle["secret_hits"][0]["path"], "leaked.py")
            # Ensure secret value is never leaked into bundle text or hit metadata.
            self.assertNotIn(fake_key, bundle["bundle_text"])
            self.assertNotIn(fake_key, json.dumps(bundle["secret_hits"]))

            reasons = {item["path"]: item["reason"] for item in bundle["skipped"]}
            self.assertEqual(reasons[".env"], "blocked-filename")
            self.assertEqual(reasons["my_secret_config.json"], "blocked-filename")
            self.assertEqual(reasons["binary.py"], "binary-nul")
            self.assertEqual(reasons["escape.py"], "symlink")

    def test_loopback_host_check(self):
        self.assertTrue(redteam_local.is_loopback_host("http://127.0.0.1:11434"))
        self.assertTrue(redteam_local.is_loopback_host("http://localhost:11434"))
        self.assertTrue(redteam_local.is_loopback_host("http://[::1]:11434"))
        self.assertFalse(redteam_local.is_loopback_host("https://example.com"))
        self.assertFalse(redteam_local.is_loopback_host("http://192.168.1.50:11434"))
        self.assertFalse(redteam_local.is_loopback_host("file:///etc/passwd"))

    def test_refuses_remote_host_by_default(self):
        with self.assertRaises(ValueError):
            redteam_local.run_local_ollama(
                messages=[{"role": "user", "content": "hi"}],
                model="qwen3.5:9b",
                num_ctx=4096,
                ollama_host="https://example.com",
                timeout_s=5,
            )

    def test_dry_run_cli_and_mocked_ollama_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "main.js").write_text("console.log('ok');\n", encoding="utf-8")

            stdout = io.StringIO()
            with mock.patch("sys.stdout", stdout):
                rc = redteam_local.main(["--repo", str(root), "--stage", "triage", "--dry-run"])
            self.assertEqual(rc, 0)
            payload = json.loads(stdout.getvalue())
            self.assertEqual(payload["included_files"], ["main.js"])

            fake_resp = mock.MagicMock()
            fake_resp.read.return_value = json.dumps({"message": {"content": "None found."}}).encode("utf-8")
            fake_resp.__enter__.return_value = fake_resp
            out_file = Path(tmp) / "report.md"
            with mock.patch("urllib.request.urlopen", return_value=fake_resp):
                rc2 = redteam_local.main(
                    ["--repo", str(root), "--stage", "full", "--model", "gemma4:12b", "--out", str(out_file)]
                )
            self.assertEqual(rc2, 0)
            self.assertIn("None found.", out_file.read_text(encoding="utf-8"))

    def test_bundle_limit_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "a.py").write_text("x = 1\n" * 40, encoding="utf-8")
            (root / "b.py").write_text("y = 2\n" * 40, encoding="utf-8")
            bundle = redteam_local.collect_repo_bundle(root, max_file_bytes=5000, max_bundle_bytes=450)
            self.assertEqual(len(bundle["included"]), 1)
            self.assertTrue(any(item["reason"] == "bundle-limit" for item in bundle["skipped"]))


if __name__ == "__main__":
    unittest.main()
