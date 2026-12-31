import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import redteam_local


def _serve(handler_cls):
    server = HTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _stop(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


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

    def test_refuses_remote_host_and_cloud_tags_by_default(self):
        with self.assertRaises(ValueError):
            redteam_local.run_local_ollama(
                messages=[{"role": "user", "content": "hi"}],
                model="qwen3.5:9b",
                num_ctx=4096,
                ollama_host="https://example.com",
                timeout_s=5,
            )
        with self.assertRaises(ValueError):
            redteam_local.run_local_ollama(
                messages=[{"role": "user", "content": "hi"}],
                model="qwen3.5:cloud",
                num_ctx=4096,
                ollama_host="http://127.0.0.1:11434",
                timeout_s=5,
            )
        self.assertTrue(redteam_local.is_cloud_model("deepseek-v3:671b-cloud"))
        self.assertFalse(redteam_local.is_cloud_model("qwen3.5:9b"))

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

            captured = {}

            def fake_open(self_opener, req, timeout=None):
                captured["body"] = json.loads(req.data.decode("utf-8"))
                resp = mock.MagicMock()
                resp.read.return_value = json.dumps({"message": {"content": "None found."}}).encode("utf-8")
                resp.__enter__.return_value = resp
                return resp

            out_file = Path(tmp) / "report.md"
            with mock.patch("urllib.request.OpenerDirector.open", new=fake_open):
                rc2 = redteam_local.main(
                    ["--repo", str(root), "--stage", "full", "--model", "gemma4:12b", "--out", str(out_file)]
                )
            self.assertEqual(rc2, 0)
            text = out_file.read_text(encoding="utf-8")
            self.assertIn("## Coverage Record", text)
            self.assertIn("None found.", text)
            self.assertEqual(captured["body"]["keep_alive"], 0)
            self.assertIs(captured["body"]["think"], False)

    def test_bundle_limit_enforced_and_marks_partial_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "a.py").write_text("x = 1\n" * 40, encoding="utf-8")
            (root / "b.py").write_text("y = 2\n" * 40, encoding="utf-8")
            bundle = redteam_local.collect_repo_bundle(root, max_file_bytes=5000, max_bundle_bytes=450)
            self.assertEqual(len(bundle["included"]), 1)
            self.assertTrue(any(item["reason"] == "bundle-limit" for item in bundle["skipped"]))
            cov = redteam_local.format_coverage_record(root, bundle, "triage", "qwen3.5:9b")
            self.assertIn("PARTIAL COVERAGE", cov)
            self.assertIn("b.py", cov)

    def test_deep_stage_and_backward_compatible_alias(self):
        self.assertEqual(redteam_local.parse_args(["--repo", ".", "--stage", "deep"]).stage, "deep")
        self.assertEqual(redteam_local.parse_args(["--repo", ".", "--stage", "exploit"]).stage, "deep")
        self.assertEqual(
            redteam_local.build_messages("deep", "sample"),
            redteam_local.build_messages("exploit", "sample"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "app.py").write_text("x = 1\n", encoding="utf-8")
            for raw_stage in ("deep", "exploit"):
                stdout = io.StringIO()
                with mock.patch("sys.stdout", stdout):
                    rc = redteam_local.main(["--repo", str(root), "--stage", raw_stage, "--dry-run"])
                self.assertEqual(rc, 0)
                self.assertEqual(json.loads(stdout.getvalue())["stage"], "deep")

    def test_missing_scanners_trigger_partial_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "app.py").write_text("x = 1\n", encoding="utf-8")

            stdout = io.StringIO()
            with mock.patch("shutil.which", return_value=None), mock.patch("sys.stdout", stdout):
                rc = redteam_local.main(["--repo", str(root), "--stage", "full", "--scanners-only"])
            self.assertEqual(rc, 0)
            out = stdout.getvalue()
            self.assertIn("PARTIAL COVERAGE", out)
            self.assertIn("not installed", out)
            self.assertIn("An empty report with partial coverage is not a clean result.", out)

    def test_osv_offline_missing_db_and_json_parsing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "requirements.txt").write_text("demo-pkg==1.0.0\n", encoding="utf-8")

            fake_missing = mock.MagicMock(returncode=127, stdout="{}", stderr="could not load db for PyPI ecosystem")
            with mock.patch("shutil.which", return_value="/usr/bin/osv-scanner"), \
                 mock.patch.object(redteam_local, "_tool_version", return_value="2.8.0"), \
                 mock.patch("subprocess.run", return_value=fake_missing):
                row, hits = redteam_local._run_osv(root, osv_online=False, env={})
            self.assertFalse(row["ok"])
            self.assertIn("offline vulnerability DB not cached", row["note"])
            self.assertEqual(hits, [])

            osv_payload = {
                "results": [
                    {
                        "source": {"path": str(root / "requirements.txt")},
                        "packages": [
                            {
                                "package": {"name": "demo-pkg", "version": "1.0.0"},
                                "groups": [{"ids": ["GHSA-0000-0000-0000"], "max_severity": "8.1"}],
                            }
                        ],
                    }
                ]
            }
            fake_hit = mock.MagicMock(returncode=1, stdout=json.dumps(osv_payload), stderr="")
            with mock.patch("shutil.which", return_value="/usr/bin/osv-scanner"), \
                 mock.patch.object(redteam_local, "_tool_version", return_value="2.8.0"), \
                 mock.patch("subprocess.run", return_value=fake_hit):
                row2, hits2 = redteam_local._run_osv(root, osv_online=False, env={})
            self.assertTrue(row2["ok"])
            self.assertEqual(len(hits2), 1)
            self.assertEqual(hits2[0]["file"], "requirements.txt")
            self.assertEqual(hits2[0]["severity"], "High")

    @unittest.skipUnless(shutil.which("semgrep"), "semgrep not installed")
    def test_bundled_semgrep_rules_match_bad_and_skip_good_fixtures(self):
        rules_dir = Path(redteam_local.__file__).resolve().parent / "rules"
        fixtures = rules_dir / "fixtures"
        row, hits = redteam_local._run_semgrep(
            fixtures,
            rules_dir / "offline-rules.yaml",
            {**os.environ, "SEMGREP_ENABLE_VERSION_CHECK": "0", "SEMGREP_SEND_METRICS": "off"},
        )
        self.assertTrue(row["ok"], msg=row)
        bad_rules = {h["rule"] for h in hits if h["file"].startswith("bad.")}
        good_hits = [h for h in hits if h["file"].startswith("good.")]
        self.assertEqual(good_hits, [], msg=f"Unexpected false positives: {good_hits}")
        expected = {
            "cwe-089-sql-interpolation-py",
            "cwe-089-sql-interpolation-js",
            "cwe-079-raw-html-js",
            "cwe-079-unsafe-template-py",
            "cwe-078-shell-exec-py",
            "cwe-078-shell-exec-js",
            "cwe-347-jwt-unverified",
            "cwe-295-tls-disabled",
            "cwe-942-cors-wildcard-credentials",
            "cwe-798-hardcoded-secret-fallback",
            "cwe-502-unsafe-yaml-py",
            "cwe-284-permissive-rls-sql",
        }
        self.assertEqual(bad_rules, expected)
        # Ensure Python FastAPI CORSMiddleware also matches in bad.py.
        bad_py_rules = {h["rule"] for h in hits if h["file"] == "bad.py"}
        self.assertIn("cwe-942-cors-wildcard-credentials", bad_py_rules)

    @unittest.skipUnless(shutil.which("gitleaks"), "gitleaks not installed")
    def test_gitleaks_detects_runtime_fake_key_without_leaking_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "leak-fixture"
            root.mkdir()
            # Synthesized at test time so no literal token pattern lives in git.
            fake_tok = "".join(["gh", "p_", "aB3dE5fG7hI9", "jK1lM3nO5pQ7", "rS9tU1vW3xY5"])
            (root / "config.py").write_text(
                f'GITHUB_TOKEN = "{fake_tok}"\n',
                encoding="utf-8",
            )
            row, hits = redteam_local._run_gitleaks(root, dict(os.environ))
            self.assertTrue(row["ok"], msg=row)
            self.assertGreaterEqual(len(hits), 1)
            serialized = json.dumps(hits)
            self.assertNotIn(fake_tok, serialized)

    @unittest.skipUnless(shutil.which("gitleaks") and shutil.which("git"), "gitleaks and git required")
    def test_gitleaks_detects_key_in_git_history_and_flags_shallow_clone_as_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "history-repo"
            src.mkdir()
            git_env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.com",
            }
            subprocess.run(["git", "init", "-q"], cwd=src, check=True, env=git_env)
            fake_tok = "".join(["gh", "p_", "zY8xW6vU4tS2", "rQ0pO9nM7lK5", "jI3hG1fE9dC7"])
            (src / "config.py").write_text(f'TOKEN = "{fake_tok}"\n', encoding="utf-8")
            subprocess.run(["git", "add", "config.py"], cwd=src, check=True, env=git_env)
            subprocess.run(["git", "commit", "-q", "-m", "add config"], cwd=src, check=True, env=git_env)

            # Remove the key from the working tree so it exists ONLY in git history.
            (src / "config.py").write_text('TOKEN = ""\n', encoding="utf-8")
            subprocess.run(["git", "add", "config.py"], cwd=src, check=True, env=git_env)
            subprocess.run(["git", "commit", "-q", "-m", "remove token"], cwd=src, check=True, env=git_env)

            row, hits = redteam_local._run_gitleaks(src, dict(os.environ))
            self.assertTrue(row["ok"], msg=row)
            self.assertEqual(row["note"], "working tree + git history")
            self.assertTrue(any("git commit" in h["message"] for h in hits), msg=hits)
            self.assertNotIn(fake_tok, json.dumps(hits))

            # Shallow clone (depth 1) misses commit 1 and must count as PARTIAL COVERAGE.
            shallow = Path(tmp) / "shallow-repo"
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", f"file://{src}", str(shallow)],
                check=True,
                env=git_env,
            )
            shallow_row, _ = redteam_local._run_gitleaks(shallow, dict(os.environ))
            self.assertFalse(shallow_row["ok"], msg=shallow_row)
            self.assertIn("shallow", shallow_row["note"])
            bundle = redteam_local.collect_repo_bundle(shallow, max_file_bytes=10_000, max_bundle_bytes=50_000)
            cov = redteam_local.format_coverage_record(
                shallow,
                bundle,
                "full",
                "none (--scanners-only)",
                scanner_result={"scanners": [shallow_row], "findings": []},
            )
            self.assertIn("PARTIAL COVERAGE", cov)
            self.assertIn("shallow", cov)

    def test_gitleaks_nonzero_exit_or_missing_report_is_not_covered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "app.py").write_text("x = 1\n", encoding="utf-8")

            fake_fail = mock.MagicMock(returncode=1, stdout="", stderr="unknown command")
            with mock.patch("shutil.which", return_value="/usr/bin/gitleaks"), \
                 mock.patch.object(redteam_local, "_tool_version", return_value="8.0.0"), \
                 mock.patch("subprocess.run", return_value=fake_fail):
                row, hits = redteam_local._run_gitleaks(root, {})
            self.assertFalse(row["ok"])
            self.assertEqual(hits, [])

            fake_no_file = mock.MagicMock(returncode=0, stdout="", stderr="")
            with mock.patch("shutil.which", return_value="/usr/bin/gitleaks"), \
                 mock.patch.object(redteam_local, "_tool_version", return_value="8.0.0"), \
                 mock.patch("subprocess.run", return_value=fake_no_file):
                row2, _ = redteam_local._run_gitleaks(root, {})
            self.assertFalse(row2["ok"])
            self.assertIn("no report file", row2["note"])

    @unittest.skipUnless(shutil.which("gitleaks"), "gitleaks not installed")
    def test_gitleaks_reports_token_in_dist_build_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "webapp"
            dist = root / "dist"
            dist.mkdir(parents=True)
            fake_tok = "".join(["gh", "p_", "mN1oP2qR3sT4", "uV5wX6yZ7aB8", "cD9eF0gH1iJ2"])
            (dist / "bundle.js").write_text(f'const t = "{fake_tok}";\n', encoding="utf-8")
            row, hits = redteam_local._run_gitleaks(root, dict(os.environ))
            self.assertTrue(row["ok"], msg=row)
            self.assertTrue(any(h["file"] == "dist/bundle.js" for h in hits), msg=hits)
            self.assertNotIn(fake_tok, json.dumps(hits))

    def test_semgrep_warn_partial_parsing_marks_not_covered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "broken.py").write_text("def oops(:\n", encoding="utf-8")
            rules = Path(redteam_local.__file__).resolve().parent / "rules" / "offline-rules.yaml"
            payload = {
                "results": [],
                "errors": [{"level": "warn", "type": "PartialParsing", "path": "broken.py"}],
            }
            fake_proc = mock.MagicMock(returncode=0, stdout=json.dumps(payload), stderr="")
            with mock.patch("shutil.which", return_value="/usr/bin/semgrep"), \
                 mock.patch.object(redteam_local, "_tool_version", return_value="1.190.0"), \
                 mock.patch("subprocess.run", return_value=fake_proc):
                row, _ = redteam_local._run_semgrep(root, rules, {})
            self.assertFalse(row["ok"])
            self.assertIn("parse", row["note"])

    def test_blocked_code_files_and_context_overflow_trigger_partial_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "app"
            root.mkdir()
            (root / "App.vue").write_text("<template><p>hi</p></template>\n", encoding="utf-8")
            (root / "Page.svelte").write_text("<script>let x = 1;</script>\n", encoding="utf-8")
            (root / "index.php").write_text("<?php echo 'ok'; ?>\n", encoding="utf-8")
            (root / "token.py").write_text("def verify(t): return bool(t)\n", encoding="utf-8")
            (root / ".env").write_text("PORT=3000\n", encoding="utf-8")

            bundle = redteam_local.collect_repo_bundle(root, max_file_bytes=10_000, max_bundle_bytes=50_000)
            included = {item["path"] for item in bundle["included"]}
            self.assertEqual(included, {"App.vue", "Page.svelte", "index.php"})

            cov = redteam_local.format_coverage_record(root, bundle, "full", "qwen3.5:9b", num_ctx=32768)
            self.assertIn("PARTIAL COVERAGE", cov)
            self.assertIn("token.py", cov)

            # Context overflow check when bundle est_tokens exceeds safe num_ctx budget.
            clean_root = Path(tmp) / "clean"
            clean_root.mkdir()
            (clean_root / "main.py").write_text("x = 1\n" * 1000, encoding="utf-8")
            big_bundle = redteam_local.collect_repo_bundle(clean_root, max_file_bytes=50_000, max_bundle_bytes=50_000)
            cov_small_ctx = redteam_local.format_coverage_record(
                clean_root, big_bundle, "full", "qwen3.5:9b", num_ctx=2048
            )
            self.assertIn("PARTIAL COVERAGE", cov_small_ctx)
            self.assertIn("Context window", cov_small_ctx)

    def test_osv_manifest_without_lockfile_marks_not_covered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "node-app"
            root.mkdir()
            (root / "package.json").write_text('{"name": "demo"}\n', encoding="utf-8")
            fake_no_lock = mock.MagicMock(returncode=128, stdout="", stderr="No package sources found")
            with mock.patch("shutil.which", return_value="/usr/bin/osv-scanner"), \
                 mock.patch.object(redteam_local, "_tool_version", return_value="2.8.0"), \
                 mock.patch("subprocess.run", return_value=fake_no_lock):
                row, _ = redteam_local._run_osv(root, osv_online=False, env={})
            self.assertFalse(row["ok"])
            self.assertIn("manifest found without a lockfile", row["note"])


class OllamaRequestHardeningTests(unittest.TestCase):
    CALL = dict(
        messages=[{"role": "user", "content": "hi"}],
        model="qwen3.5:9b",
        num_ctx=4096,
        timeout_s=5,
    )

    def test_redirect_is_refused_and_target_is_never_contacted(self):
        target_hits = []

        class Target(BaseHTTPRequestHandler):
            def do_POST(self):
                target_hits.append(self.path)
                body = json.dumps({"message": {"content": "reached"}}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        target, target_thread = _serve(Target)
        target_url = f"http://127.0.0.1:{target.server_address[1]}/api/chat"

        class Redirector(BaseHTTPRequestHandler):
            def do_POST(self):
                self.send_response(307)
                self.send_header("Location", target_url)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        redirector, redirector_thread = _serve(Redirector)
        try:
            host = f"http://127.0.0.1:{redirector.server_address[1]}"
            with self.assertRaises(RuntimeError) as ctx:
                redteam_local.run_local_ollama(ollama_host=host, **self.CALL)
            self.assertIn("redirect", str(ctx.exception))
            self.assertEqual(target_hits, [])
        finally:
            _stop(redirector, redirector_thread)
            _stop(target, target_thread)

    def test_loopback_request_ignores_system_proxy(self):
        seen = []

        class Ollama(BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append(self.path)
                body = json.dumps({"message": {"content": "direct"}}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server, thread = _serve(Ollama)
        try:
            host = f"http://127.0.0.1:{server.server_address[1]}"
            # Point every proxy variable at a closed port; a proxied request would fail.
            env = {k: "http://127.0.0.1:9" for k in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY")}
            env["no_proxy"] = env["NO_PROXY"] = ""
            with mock.patch.dict(os.environ, env):
                out = redteam_local.run_local_ollama(ollama_host=host, **self.CALL)
            self.assertEqual(out, "direct")
            self.assertEqual(seen, ["/api/chat"])
        finally:
            _stop(server, thread)

    def test_opener_keeps_system_proxies_for_explicit_remote_hosts(self):
        env = {"https_proxy": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9"}
        with mock.patch.dict(os.environ, env):
            loopback = redteam_local.build_ollama_opener("https://127.0.0.1:11434/api/chat")
            remote = redteam_local.build_ollama_opener("https://example.com/api/chat")
        has_proxy = lambda op: any(isinstance(h, urllib.request.ProxyHandler) for h in op.handlers)
        self.assertFalse(has_proxy(loopback))
        self.assertTrue(has_proxy(remote))
        for op in (loopback, remote):
            self.assertTrue(any(isinstance(h, redteam_local._NoRedirectHandler) for h in op.handlers))


if __name__ == "__main__":
    unittest.main()
