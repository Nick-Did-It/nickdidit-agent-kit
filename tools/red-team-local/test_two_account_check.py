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
                if self.path == "/api/me":
                    if auth == "Bearer tok-a":
                        body = json.dumps({"user": "alice"}).encode()
                        self.send_response(200)
                    elif auth == "Bearer tok-b":
                        body = json.dumps({"user": "bob"}).encode()
                        self.send_response(200)
                    else:
                        body = json.dumps({"error": "denied"}).encode()
                        self.send_response(401)
                elif auth == "Bearer tok-a":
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
                    paths=["/api/me", "/api/private", "/api/logout", "/api/deleteAccount", "/api/logoutAll"],
                    user_a_header=("Authorization", "Bearer tok-a"),
                    user_b_header=("Authorization", "Bearer tok-b"),
                )
            # Hostname resolved exactly once for the whole run; requests connect directly to the resolved loopback IP.
            self.assertEqual(calls[0], "localtest.invalid")
            self.assertEqual(calls.count("localtest.invalid"), 1)
            self.assertTrue(all(host == "127.0.0.1" for host in calls[1:]))
            self.assertEqual(set(seen_methods), {"GET"})
            # Logout/delete camelCase paths must never hit the server.
            self.assertEqual(seen_paths, ["/api/me"] * 3 + ["/api/private"] * 3)
            by_path = {r["path"]: r for r in report["results"]}
            self.assertEqual(by_path["/api/private"]["verdict"], "REFUSED")
            self.assertEqual(by_path["/api/logout"]["verdict"], "SKIPPED")
            self.assertEqual(by_path["/api/deleteAccount"]["verdict"], "SKIPPED")
            self.assertEqual(by_path["/api/logoutAll"]["verdict"], "SKIPPED")
        finally:
            _stop(server, thread)

    def test_stale_account_b_header_marks_partial_instead_of_ok(self):
        class OnlyAApp(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.headers.get("Cookie") == "sid=valid-a":
                    body = b'{"invoice":101}'
                    self.send_response(200)
                else:
                    body = b'{"error":"unauthorized"}'
                    self.send_response(401)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server, thread = _serve(OnlyAApp)
        port = server.server_address[1]
        try:
            report = two_account_check.run_checks(
                base_url=f"http://127.0.0.1:{port}",
                paths=["/api/invoices/101"],
                user_a_header=("Cookie", "sid=valid-a"),
                user_b_header=("Cookie", "sid=expired-b"),
            )
            self.assertFalse(report["account_b_authenticated"])
            row = report["results"][0]
            self.assertEqual(row["verdict"], "PARTIAL")
            self.assertEqual(row["next_step"], "Partial")
            md = two_account_check.render_markdown(report)
            self.assertIn("PARTIAL COVERAGE", md)
        finally:
            _stop(server, thread)

    def test_stale_account_b_header_with_public_routes_still_marks_partial(self):
        server = demo_app.create_server("127.0.0.1", 0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            tok_a = demo_app.make_token("alice@example.com")
            report = two_account_check.run_checks(
                base_url=f"http://127.0.0.1:{port}",
                paths=["/api/health", "/api/me", "/api/invoices/101", "/api/admin/export", "/api/DeleteAccount"],
                user_a_header=("Cookie", f"session={tok_a}"),
                user_b_header=("Cookie", "session=stale-invalid-token"),
            )
            self.assertFalse(report["account_b_authenticated"])
            by_path = {r["path"]: r for r in report["results"]}
            self.assertEqual(by_path["/api/invoices/101"]["verdict"], "PARTIAL")
            self.assertEqual(by_path["/api/invoices/101"]["next_step"], "Partial")
            self.assertEqual(by_path["/api/me"]["verdict"], "PARTIAL")
            self.assertEqual(by_path["/api/DeleteAccount"]["verdict"], "SKIPPED")
            md = two_account_check.render_markdown(report)
            self.assertIn("PARTIAL COVERAGE", md)
            self.assertIn("signed-out visitor could not get", md)
        finally:
            _stop(server, thread)

    def test_redirects_use_no_dns_and_do_not_hide_idor_on_signed_out_redirect(self):
        class RedirectApp(BaseHTTPRequestHandler):
            def do_GET(self):
                cookie = self.headers.get("Cookie", "")
                if self.path == "/api/me":
                    if cookie == "sid=a":
                        body = b'{"user":"a"}'
                        self.send_response(200)
                    elif cookie == "sid=b":
                        body = b'{"user":"b"}'
                        self.send_response(200)
                    else:
                        body = b'{"error":"denied"}'
                        self.send_response(401)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path == "/bounce-out":
                    self.send_response(302)
                    self.send_header("Location", "//evil.example/landing")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if self.path == "/bounce-login":
                    if cookie == "sid=a":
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
                if self.path == "/idor-sso":
                    if cookie in ("sid=a", "sid=b"):
                        body = b'{"invoice":101,"owner":"alice"}'
                        self.send_response(200)
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                    else:
                        self.send_response(302)
                        self.send_header("Location", "https://sso.example.com/login")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                    return
                self.send_response(404)
                self.end_headers()

            def log_message(self, *args):
                pass

        server, thread = _serve(RedirectApp)
        port = server.server_address[1]
        real_getaddrinfo = socket.getaddrinfo
        dns_hosts = []

        def spy_getaddrinfo(host, p, *args, **kwargs):
            dns_hosts.append(host)
            return real_getaddrinfo(host, p, *args, **kwargs)

        try:
            with mock.patch("socket.getaddrinfo", side_effect=spy_getaddrinfo):
                report = two_account_check.run_checks(
                    base_url=f"http://127.0.0.1:{port}",
                    paths=["/api/me", "/bounce-out", "/bounce-login", "/idor-sso"],
                    user_a_header=("Cookie", "sid=a"),
                    user_b_header=("Cookie", "sid=b"),
                )
            # Zero DNS queries for off-loopback Location headers.
            self.assertNotIn("evil.example", dns_hosts)
            self.assertNotIn("sso.example.com", dns_hosts)
            by_path = {r["path"]: r for r in report["results"]}
            self.assertEqual(by_path["/bounce-out"]["verdict"], "REDIRECT-REFUSED")
            self.assertEqual(by_path["/bounce-login"]["verdict"], "REFUSED")
            # Signed-out SSO redirect must NOT hide Account B reading Account A's invoice.
            self.assertEqual(by_path["/idor-sso"]["verdict"], "POSSIBLE-IDOR")
            self.assertEqual(by_path["/idor-sso"]["next_step"], "Check")
            self.assertIn("redirecting off loopback", by_path["/idor-sso"]["note"])

            # Malformed / backslash / triple-slash Locations fail closed without DNS or raising.
            self.assertFalse(two_account_check.redirect_stays_loopback("http://127.0.0.1:8787", "/\\evil.example"))
            self.assertFalse(two_account_check.redirect_stays_loopback("http://127.0.0.1:8787", "///evil.example"))
            self.assertFalse(two_account_check.redirect_stays_loopback("http://127.0.0.1:8787", "http:///evil.example"))
            self.assertFalse(two_account_check.redirect_stays_loopback("http://127.0.0.1:8787", "http://[::1"))
            self.assertFalse(two_account_check.redirect_stays_loopback("http://127.0.0.1:8787", "http://127.0.0.1:abc"))
        finally:
            _stop(server, thread)

    def test_error_text_never_leaks_unredacted_path_or_query_secret(self):
        server = demo_app.create_server("127.0.0.1", 0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            secret = "LEAKME-KEY-55555"
            report = two_account_check.run_checks(
                base_url=f"http://127.0.0.1:{port}",
                paths=[f"/api/y?q=a b&apikey={secret}", f"/api/nonascii-\u00e9?token={secret}"],
                user_a_header=("Cookie", "session=a"),
                user_b_header=("Cookie", "session=b"),
            )
            md = two_account_check.render_markdown(report)
            serialized = json.dumps(report)
            self.assertNotIn(secret, md)
            self.assertNotIn(secret, serialized)
            self.assertEqual(report["results"][0]["verdict"], "ERROR")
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
        self.assertEqual(
            two_account_check.redact_path("/reset/Zx81kq0PshortTok"),
            "/reset/[redacted]",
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
