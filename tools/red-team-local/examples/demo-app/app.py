#!/usr/bin/env python3
"""BROKEN ON PURPOSE -- NEVER DEPLOY.

Small local demo app for testing and demonstrating `red-team-local` and
`two_account_check.py`. Uses Python standard library only, binds strictly to
127.0.0.1, and seeds made-up data for two test accounts (Alice and Bob).
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import ipaddress
import json
import os
import sqlite3
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8787

SESSION_SECRET = os.environ.get("SESSION_SECRET", "demo-signing-secret-do-not-use")

DEMO_USERS = {
    "alice@example.com": {"id": 1, "name": "Alice", "role": "customer", "password": "alice-demo-password"},
    "bob@example.com": {"id": 2, "name": "Bob", "role": "customer", "password": "bob-demo-password"},
}


def make_token(email: str) -> str:
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), email.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{email}|{sig}"


def parse_token(cookie_header: str) -> dict | None:
    for part in cookie_header.split(";"):
        name, _, value = part.strip().partition("=")
        if name != "session":
            continue
        email, _, sig = value.partition("|")
        if email in DEMO_USERS and hmac.compare_digest(make_token(email), f"{email}|{sig}"):
            return {"email": email, **DEMO_USERS[email]}
    return None


def build_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE invoices (
            id INTEGER PRIMARY KEY,
            owner_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            total_cents INTEGER NOT NULL,
            notes TEXT NOT NULL
        );
        INSERT INTO invoices VALUES
            (101, 1, 'Logo redesign', 120000, 'Private billing note for Alice'),
            (102, 2, 'Landing page copy', 45000, 'Private billing note for Bob');
        """
    )
    return conn


def make_handler(db: sqlite3.Connection):
    class DemoHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, body: dict | list) -> None:
            raw = json.dumps(body, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _current_user(self) -> dict | None:
            return parse_token(self.headers.get("Cookie", ""))

        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)

            if path == "/api/health":
                self._send_json(200, {"status": "ok", "app": "demo-invoices"})
                return

            if path == "/api/me":
                user = self._current_user()
                if not user:
                    self._send_json(401, {"error": "sign-in required"})
                    return
                self._send_json(200, {"id": user["id"], "email": user["email"], "name": user["name"]})
                return

            if path.startswith("/api/invoices/"):
                user = self._current_user()
                if not user:
                    self._send_json(401, {"error": "sign-in required"})
                    return
                raw_id = path.removeprefix("/api/invoices/")
                if not raw_id.isdigit():
                    self._send_json(400, {"error": "invalid invoice id"})
                    return
                row = db.execute("SELECT id, owner_id, title, total_cents, notes FROM invoices WHERE id = ?", (int(raw_id),)).fetchone()
                if not row:
                    self._send_json(404, {"error": "not found"})
                    return
                self._send_json(200, dict(row))
                return

            if path == "/api/search":
                user = self._current_user()
                if not user:
                    self._send_json(401, {"error": "sign-in required"})
                    return
                term = (query.get("q") or [""])[0]
                rows = db.execute(
                    f"SELECT id, title, total_cents FROM invoices WHERE owner_id = {user['id']} AND title LIKE '%{term}%'"
                ).fetchall()
                self._send_json(200, {"items": [dict(r) for r in rows]})
                return

            if path == "/api/admin/export":
                rows = db.execute("SELECT id, owner_id, title, total_cents, notes FROM invoices").fetchall()
                self._send_json(200, {"invoices": [dict(r) for r in rows]})
                return

            self._send_json(404, {"error": "not found"})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path != "/api/login":
                self._send_json(404, {"error": "not found"})
                return
            length = min(int(self.headers.get("Content-Length", "0") or 0), 4096)
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            except ValueError:
                self._send_json(400, {"error": "invalid json"})
                return
            email = str(body.get("email", ""))
            password = str(body.get("password", ""))
            user = DEMO_USERS.get(email)
            if not user or user["password"] != password:
                self._send_json(401, {"error": "invalid credentials"})
                return
            token = make_token(email)
            raw = json.dumps({"ok": True, "email": email}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Set-Cookie", f"session={token}; Path=/; HttpOnly")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format: str, *args) -> None:
            return

    return DemoHandler


def create_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> HTTPServer:
    if host != "localhost":
        try:
            is_local = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_local = False
        if not is_local:
            raise ValueError(f"Demo app binds to loopback only, refusing host {host!r}.")
    return HTTPServer((host, port), make_handler(build_db()))


def main() -> int:
    parser = argparse.ArgumentParser(description="BROKEN ON PURPOSE local demo app (127.0.0.1 only).")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    server = create_server(DEFAULT_HOST, args.port)
    print(f"Demo app running on http://{DEFAULT_HOST}:{args.port} (BROKEN ON PURPOSE -- NEVER DEPLOY)")
    print(f"  User A cookie: Cookie: session={make_token('alice@example.com')}")
    print(f"  User B cookie: Cookie: session={make_token('bob@example.com')}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
