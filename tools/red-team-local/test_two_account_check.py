import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import two_account_check

DEMO_DIR = Path(__file__).resolve().parent / "examples" / "demo-app"
if str(DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(DEMO_DIR))
import app as demo_app  # noqa: E402


def _serve(handler_cls):
    server = HTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _stop(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


class TwoAccountCheckTests(unittest.TestCase):
    def test_resolve_loopback_allows_local_and_refuses_remote_or_mixed_dns(self):
        t1 = two_account_check.resolve_loopback_target("http://127.0.0.1:8787")
        self.assertEqual(t1.resolved_ip, "127.0.0.1")
        self.assertEqual(t1.port, 8787)

        for bad in (
            "https://example.com",
            "http://192.168.1.10:3000",
            "http://169.254.169.254",
            "http://user:pass@127.0.0.1:8787",
            "http://127.0.0.1:8787/api",
            "ftp://127.0.0.1:21",
        ):
            with self.assertRaises(ValueError, msg=f"Should refuse {bad}"):
                two_account_check.resolve_loopback_target(bad)

        mixed_dns = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 8080)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 8080)),
        ]
        with mock.patch("socket.getaddrinfo", return_value=mixed_dns):
            with self.assertRaises(ValueError):
                two_account_check.resolve_loopback_target("http://dual.example:8080")

    def test_resolves_hostname_once_and_ignores_env_proxies(self):
        seen_methods = []
        seen_paths = []

        class LocalApp(BaseHTTPRequestHandler):
            def do_GET(self):
                seen_methods.append(self.command)
                seen_paths.append(self.path)
                auth = self.headers.get("Authorization", "")
                if auth == "Bearer tok-a":
                    body = json.dumps({"owner": "a", "secret": "only-a"}).encode()
                    self.send_response(200)
                else:
                    body = json.dumps({"error": "denied"}).encode()
                    self.send_response(403)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server, thread = _serve(LocalApp)
        port = server.server_address[1]
        real_getaddrinfo = socket.getaddrinfo
        calls = []

        def counting_getaddrinfo(host, p, *args, **kwargs):
            calls.append(host)
            if host == "localtest.invalid":
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", int(p)))]
            return real_getaddrinfo(host, p, *args, **kwargs)

        proxy_env = {k: "http://127.0.0.1:9" for k in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY")}
        proxy_env["no_proxy"] = proxy_env["NO_PROXY"] = ""
        try:
            with mock.patch("socket.getaddrinfo", side_effect=counting_getaddrinfo), \
                 mock.patch.dict(os.environ, proxy_env):
                report = two_account_check.run_checks(
                    base_url=f"http://localtest.invalid:{port}",
                    paths=["/api/private", "/api/logout"],
                    user_a_header=("Authorization", "Bearer tok-a"),
                    user_b_header=("Authorization", "Bearer tok-b"),
                )
            # Hostname resolved exactly once for the whole run; requests connect directly to the resolved loopback IP.
            self.assertEqual(calls[0], "localtest.invalid")
            self.assertEqual(calls.count("localtest.invalid"), 1)
            self.assertTrue(all(host == "127.0.0.1" for host in calls[1:]))
            self.assertEqual(set(seen_methods), {"GET"})
            # Logout path must never hit the server.
            self.assertEqual(seen_paths, ["/api/private", "/api/private", "/api/private"])
            by_path = {r["path"]: r for r in report["results"]}
            self.assertEqual(by_path["/api/private"]["verdict"], "REFUSED")
            self.assertEqual(by_path["/api/logout"]["verdict"], "SKIPPED")
        finally:
            _stop(server, thread)

    def test_redirects_never_followed_and_external_redirect_flagged(self):
        class RedirectApp(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/bounce-out":
                    self.send_response(302)
                    self.send_header("Location", "https://example.com/landing")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if self.path == "/bounce-login":
                    if self.headers.get("Cookie") == "sid=a":
                        body = b'{"ok":true}'
                        self.send_response(200)
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                    else:
                        self.send_response(302)
                        self.send_header("Location", "/login")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                    return
                self.send_response(404)
                self.end_headers()

            def log_message(self, *args):
                pass

        server, thread = _serve(RedirectApp)
        port = server.server_address[1]
        try:
            report = two_account_check.run_checks(
                base_url=f"http://127.0.0.1:{port}",
                paths=["/bounce-out", "/bounce-login"],
                user_a_header=("Cookie", "sid=a"),
                user_b_header=("Cookie", "sid=b"),
            )
            by_path = {r["path"]: r for r in report["results"]}
            self.assertEqual(by_path["/bounce-out"]["verdict"], "REDIRECT-REFUSED")
            self.assertEqual(by_path["/bounce-login"]["verdict"], "REFUSED")
        finally:
            _stop(server, thread)

    def test_no_method_switch_exists_on_cli(self):
        with self.assertRaises(SystemExit):
            two_account_check.parse_args(["--base-url", "http://127.0.0.1:8787", "--paths", "/a", "--method", "POST"])

    def test_redact_path_hides_tokens_and_emails(self):
        self.assertEqual(
            two_account_check.redact_path("/users/alice@example.com/items?token=abc999&page=2"),
            "/users/[redacted]/items?token=[redacted]&page=2",
        )

    def test_live_demo_app_detects_idor_and_open_admin_without_leaking_secrets(self):
        server = demo_app.create_server("127.0.0.1", 0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            tok_a = demo_app.make_token("alice@example.com")
            tok_b = demo_app.make_token("bob@example.com")
            with tempfile.TemporaryDirectory() as tmp:
                md_out = Path(tmp) / "two-account.md"
                json_out = Path(tmp) / "two-account.json"
                env = {"USER_A_COOKIE": f"Cookie: session={tok_a}", "USER_B_COOKIE": f"Cookie: session={tok_b}"}
                with mock.patch.dict(os.environ, env):
                    rc = two_account_check.main(
                        [
                            "--base-url", f"http://127.0.0.1:{port}",
                            "--paths", "/api/health", "/api/me", "/api/invoices/101", "/api/admin/export", "/api/logout",
                            "--user-a-header-env", "USER_A_COOKIE",
                            "--user-b-header-env", "USER_B_COOKIE",
                            "--out", str(md_out),
                            "--json-out", str(json_out),
                        ]
                    )
                self.assertEqual(rc, 0)
                md = md_out.read_text(encoding="utf-8")
                data = json.loads(json_out.read_text(encoding="utf-8"))
                by_path = {r["path"]: r for r in data["results"]}

                self.assertEqual(by_path["/api/invoices/101"]["verdict"], "POSSIBLE-IDOR")
                self.assertEqual(by_path["/api/invoices/101"]["next_step"], "Check")
                self.assertEqual(by_path["/api/admin/export"]["verdict"], "OPEN-WITHOUT-AUTH")
                self.assertEqual(by_path["/api/admin/export"]["next_step"], "Check")
                self.assertEqual(by_path["/api/health"]["verdict"], "OPEN-WITHOUT-AUTH")
                self.assertEqual(by_path["/api/health"]["next_step"], "Check")
                self.assertEqual(by_path["/api/me"]["verdict"], "CHECK-SCOPE")
                self.assertEqual(by_path["/api/me"]["next_step"], "Verify")
                self.assertEqual(by_path["/api/logout"]["verdict"], "SKIPPED")
                self.assertEqual(by_path["/api/logout"]["next_step"], "Skipped")
                self.assertIn("| Next step | Verdict |", md)
                self.assertNotIn("| High |", md)
                self.assertIn("Equal answers can be fine for public pages", md)

                # Never write cookies or private response bodies to reports.
                for text in (md, json.dumps(data)):
                    self.assertNotIn(tok_a, text)
                    self.assertNotIn(tok_b, text)
                    self.assertNotIn("Private billing note for Alice", text)
        finally:
            _stop(server, thread)


if __name__ == "__main__":
    unittest.main()
