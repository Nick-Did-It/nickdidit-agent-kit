#!/usr/bin/env python3
"""Loopback-only two-account access-control checker (GET only).

Zero third-party dependencies (Python 3.9+ standard library only).
Sends HTTP GET requests to your own local development server as Account A,
Account B, and a signed-out visitor, then compares status codes and response
data to flag possible cross-account reads (IDOR / BOLA) or missing auth checks.

Safety rules enforced in code:
  - Loopback hosts only: resolves the hostname once, verifies every resolved
    address is loopback (127.0.0.1, ::1, etc.), and connects directly to that
    resolved IP with no environment proxy.
  - Refuses HTTP redirects: never follows 3xx responses, and flags any redirect
    whose Location target leaves loopback.
  - HTTP GET only (no switch to send mutating methods) and skips logout/delete
    paths so test sessions are not changed.
  - Never prints or writes cookies, Authorization headers, or response bodies.
"""

from __future__ import annotations

import argparse
import difflib
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import sys
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SKIP_PATH_RE = re.compile(
    r"(?:^|[/._-])(?:[lL]og[-_]?[oO]ut|[sS]ign[-_]?[oO]ut|[sS]ign[-_]?[oO]ff|[dD]elete|[rR]emove|[dD]estroy|[rR]evoke|[uU]nsubscribe)(?:$|[/._?&-]|[A-Z])",
)
SKIP_PATH_CI_RE = re.compile(
    r"(?:^|[/._-])(?:log[-_]?out|sign[-_]?out|sign[-_]?off|delete|remove|destroy|revoke|unsubscribe)(?:$|[/._?&-])",
    re.IGNORECASE,
)
SENSITIVE_QUERY_KEY_RE = re.compile(
    r"(?:token|key|secret|sig|signature|code|session|sid|jwt|auth|pass|password|state|nonce|otp|ticket)",
    re.IGNORECASE,
)
UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
ENFORCED_CODES = frozenset({401, 403, 404, 405, 422})
MAX_BODY_BYTES = 131_072


@dataclass(frozen=True)
class LoopbackTarget:
    scheme: str
    hostname: str
    resolved_ip: str
    resolved_ips: tuple[str, ...]
    port: int
    host_header: str
    origin: str


@dataclass(frozen=True)
class HttpResult:
    status: int
    content_type: str
    body: str
    location: str = ""
    error: str = ""


def _is_loopback_ip(raw_ip: str) -> bool:
    clean = raw_ip.split("%", 1)[0]
    try:
        return ipaddress.ip_address(clean).is_loopback
    except ValueError:
        return False


def resolve_loopback_target(base_url: str) -> LoopbackTarget:
    """Validate base_url, resolve its hostname once, and require loopback IPs only."""
    parsed = urllib.parse.urlsplit(base_url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported scheme {parsed.scheme!r}; use http:// or https://.")
    if not parsed.hostname or parsed.username or parsed.password or "@" in parsed.netloc:
        raise ValueError(f"Invalid base URL {base_url!r}; userinfo is not allowed.")
    if parsed.query or parsed.fragment:
        raise ValueError("Base URL must not include a query string or fragment.")
    if parsed.path not in ("", "/"):
        raise ValueError("Base URL must be an origin only (pass endpoints via --paths).")

    hostname = parsed.hostname.lower()
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Could not resolve host {hostname!r}: {exc}") from exc

    ips = [str(info[4][0]) for info in infos if info and info[4]]
    if not ips or not all(_is_loopback_ip(ip) for ip in ips):
        raise ValueError(
            f"Refusing non-loopback target {base_url!r}. "
            "two_account_check.py only connects to 127.0.0.1, localhost, or ::1."
        )

    unique_ips: list[str] = []
    for raw in ips:
        clean = raw.split("%", 1)[0]
        if clean not in unique_ips:
            unique_ips.append(clean)
    # Prefer IPv4 loopback first when both 127.0.0.1 and ::1 resolve (common for local dev servers).
    unique_ips.sort(key=lambda ip: 0 if ":" not in ip else 1)
    resolved_ip = unique_ips[0]
    default_port = 443 if parsed.scheme == "https" else 80
    bracket_host = f"[{hostname}]" if ":" in hostname else hostname
    host_header = bracket_host if port == default_port else f"{bracket_host}:{port}"
    origin = f"{parsed.scheme}://{host_header}"
    return LoopbackTarget(
        scheme=parsed.scheme,
        hostname=hostname,
        resolved_ip=resolved_ip,
        resolved_ips=tuple(unique_ips),
        port=port,
        host_header=host_header,
        origin=origin,
    )


def redirect_stays_loopback(base_origin: str, location: str, target_hostname: str = "") -> bool:
    """Decide without DNS whether a redirect Location stays on loopback."""
    loc = location.strip()
    if not loc:
        return True
    if "\\" in loc or re.match(r"^(?:https?:)?/{3,}", loc, re.IGNORECASE):
        return False
    try:
        resolved = urllib.parse.urljoin(base_origin + "/", loc)
        parsed = urllib.parse.urlsplit(resolved)
        _ = parsed.port
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or not parsed.hostname or "@" in parsed.netloc:
        return False
    host = parsed.hostname.lower()
    if _is_loopback_ip(host) or host == "localhost":
        return True
    if target_hostname and host == target_hostname.lower():
        return True
    return False


def send_loopback_get(
    target: LoopbackTarget,
    path: str,
    auth_header: tuple[str, str] | None = None,
    timeout_s: int = 10,
) -> HttpResult:
    """Send one direct HTTP GET to the pre-resolved loopback IP (no proxy, no redirects)."""
    req_path = path if path.startswith("/") else "/" + path
    headers = {
        "Host": target.host_header,
        "Accept": "application/json, text/plain, text/html;q=0.8, */*;q=0.5",
        "Accept-Encoding": "identity",
        "Connection": "close",
    }
    if auth_header is not None:
        headers[auth_header[0]] = auth_header[1]

    last_error = ""
    for ip in target.resolved_ips:
        conn: http.client.HTTPConnection
        if target.scheme == "https":
            conn = http.client.HTTPSConnection(
                ip,
                target.port,
                timeout=timeout_s,
                context=ssl.create_default_context(),
            )
        else:
            conn = http.client.HTTPConnection(
                ip,
                target.port,
                timeout=timeout_s,
            )

        try:
            conn.request("GET", req_path, headers=headers)
            resp = conn.getresponse()
            raw = resp.read(MAX_BODY_BYTES).decode("utf-8", errors="replace")
            ctype = resp.getheader("Content-Type", "")
            location = resp.getheader("Location", "")
            return HttpResult(status=resp.status, content_type=ctype, body=raw, location=location)
        except ConnectionRefusedError as exc:
            last_error = type(exc).__name__
            continue
        except (OSError, http.client.HTTPException, UnicodeEncodeError, ValueError) as exc:
            # Never include raw exception text, which can quote unredacted URLs or headers.
            return HttpResult(status=0, content_type="", body="", error=type(exc).__name__)
        finally:
            conn.close()

    return HttpResult(status=0, content_type="", body="", error=last_error or "ConnectionRefusedError")


def redact_path(path: str) -> str:
    """Mask token-like path segments and sensitive query values before reporting."""
    def looks_sensitive(piece: str) -> bool:
        decoded = urllib.parse.unquote(piece)
        if "@" in decoded or decoded.startswith("eyJ"):
            return True
        if len(decoded) >= 20 and not UUID_RE.fullmatch(decoded) and any(ch.isdigit() for ch in decoded):
            return True
        if (
            len(decoded) >= 12
            and not UUID_RE.fullmatch(decoded)
            and any(ch.isdigit() for ch in decoded)
            and any(ch.isupper() for ch in decoded)
            and any(ch.islower() for ch in decoded)
        ):
            return True
        return False

    clean, sep, query = path.partition("?")
    segments = [
        "[redacted]" if seg and looks_sensitive(seg) else seg
        for seg in clean.split("/")
    ]
    if not sep:
        return "/".join(segments)

    out_pairs: list[str] = []
    for pair in query.split("&"):
        if not pair:
            continue
        k, eq, v = pair.partition("=")
        if eq and (SENSITIVE_QUERY_KEY_RE.search(k) or looks_sensitive(v)):
            out_pairs.append(f"{k}=[redacted]")
        elif looks_sensitive(k):
            out_pairs.append("[redacted]")
        else:
            out_pairs.append(pair)
    return "/".join(segments) + ("?" + "&".join(out_pairs) if out_pairs else "")


def _extract_json_leaves(node: Any, prefix: tuple[str, ...] = ()) -> set[tuple[tuple[str, ...], str]]:
    if isinstance(node, dict):
        leaves: set[tuple[tuple[str, ...], str]] = set()
        for k, v in node.items():
            leaves.update(_extract_json_leaves(v, (*prefix, str(k))))
        return leaves
    if isinstance(node, list):
        leaves = set()
        for item in node:
            leaves.update(_extract_json_leaves(item, (*prefix, "[]")))
        return leaves
    return {(prefix, repr(node))}


def response_overlap(body_a: str, body_b: str) -> float:
    """Return 0.0..1.0 overlap of concrete values between two responses."""
    if not body_a and not body_b:
        return 1.0
    if not body_a or not body_b:
        return 0.0
    if body_a == body_b:
        return 1.0
    try:
        parsed_a = json.loads(body_a)
        parsed_b = json.loads(body_b)
    except ValueError:
        return round(difflib.SequenceMatcher(None, body_a[:4000], body_b[:4000]).ratio(), 3)
    leaves_a = _extract_json_leaves(parsed_a)
    leaves_b = _extract_json_leaves(parsed_b)
    union = leaves_a | leaves_b
    if not union:
        return 1.0
    return round(len(leaves_a & leaves_b) / len(union), 3)


def compare_endpoint(
    path: str,
    base_origin: str,
    res_a: HttpResult,
    res_b: HttpResult | None,
    res_anon: HttpResult | None,
    target_hostname: str = "",
) -> dict[str, Any]:
    """Classify one GET path from Account A, Account B, and signed-out responses."""
    safe = redact_path(path)

    for label, res in (("Account A", res_a), ("Account B", res_b), ("Signed out", res_anon)):
        if res is None:
            continue
        if res.error:
            return {
                "path": safe,
                "verdict": "ERROR",
                "next_step": "Retry",
                "user_a_status": res_a.status,
                "user_b_status": res_b.status if res_b else None,
                "signed_out_status": res_anon.status if res_anon else None,
                "note": f"{label} request failed ({res.error}).",
            }

    if res_a.status in REDIRECT_CODES and not redirect_stays_loopback(base_origin, res_a.location, target_hostname):
        return {
            "path": safe,
            "verdict": "REDIRECT-REFUSED",
            "next_step": "Check",
            "user_a_status": res_a.status,
            "user_b_status": res_b.status if res_b else None,
            "signed_out_status": res_anon.status if res_anon else None,
            "note": f"Account A received HTTP {res_a.status} redirecting off loopback (refused; check open redirect).",
        }

    if not (200 <= res_a.status < 300):
        return {
            "path": safe,
            "verdict": "SKIPPED",
            "next_step": "Skipped",
            "user_a_status": res_a.status,
            "user_b_status": res_b.status if res_b else None,
            "signed_out_status": res_anon.status if res_anon else None,
            "note": f"Account A returned HTTP {res_a.status} (not 2xx); nothing to compare.",
        }

    notes: list[str] = []
    verdict = "REFUSED"
    next_step = "OK"

    def elevate(new_verdict: str, new_step: str, note: str) -> None:
        nonlocal verdict, next_step
        rank = {"Check": 0, "Verify": 1, "Retry": 2, "Partial": 3, "OK": 4, "Skipped": 5}
        notes.append(note)
        if rank[new_step] < rank[next_step] or (verdict == "REFUSED" and rank[new_step] == rank[next_step]):
            verdict = new_verdict
            next_step = new_step

    if res_anon is not None and 200 <= res_anon.status < 300:
        ov = response_overlap(res_a.body, res_anon.body)
        if ov >= 0.7:
            elevate(
                "OPEN-WITHOUT-AUTH",
                "Check",
                f"Signed-out GET returned HTTP {res_anon.status} with matching data (overlap {ov}); confirm whether this route is intentionally public.",
            )
        else:
            elevate(
                "OPEN-WITHOUT-AUTH",
                "Check",
                f"Signed-out GET returned HTTP {res_anon.status} (overlap {ov}); confirm whether public access is expected.",
            )
    elif res_anon is not None and res_anon.status in REDIRECT_CODES:
        if not redirect_stays_loopback(base_origin, res_anon.location, target_hostname):
            notes.append(f"Signed-out GET received HTTP {res_anon.status} redirecting off loopback (not followed).")
    elif res_anon is not None and res_anon.status not in ENFORCED_CODES:
        elevate("UNCLEAR", "Retry", f"Signed-out GET returned HTTP {res_anon.status}; verify manually.")

    if res_b is not None and 200 <= res_b.status < 300:
        ov = response_overlap(res_a.body, res_b.body)
        if ov >= 0.7:
            elevate(
                "POSSIBLE-IDOR",
                "Check",
                f"Account B returned HTTP {res_b.status} with the same data as Account A (overlap {ov}); verify owner check if this is private.",
            )
        else:
            elevate(
                "CHECK-SCOPE",
                "Verify",
                f"Account B returned HTTP {res_b.status} with different data (overlap {ov}); typical for own-profile routes, confirm owner scoping.",
            )
    elif res_b is not None and res_b.status in REDIRECT_CODES:
        if not redirect_stays_loopback(base_origin, res_b.location, target_hostname):
            notes.append(f"Account B GET received HTTP {res_b.status} redirecting off loopback (not followed).")
    elif res_b is not None and res_b.status not in ENFORCED_CODES:
        elevate("UNCLEAR", "Retry", f"Account B returned HTTP {res_b.status}; verify manually.")

    if verdict == "REFUSED":
        if res_b is None or res_anon is None:
            verdict = "PARTIAL"
            next_step = "Partial"
            notes.append("Only one comparison context ran; supply both Account B and signed-out checks for full coverage.")
        else:
            notes.insert(0, "Account B and signed-out requests were refused.")

    return {
        "path": safe,
        "verdict": verdict,
        "next_step": next_step,
        "user_a_status": res_a.status,
        "user_b_status": res_b.status if res_b else None,
        "signed_out_status": res_anon.status if res_anon else None,
        "note": " ".join(notes),
    }


def parse_header(raw: str) -> tuple[str, str]:
    if ":" not in raw:
        raise ValueError("Header must use 'Name: value' format.")
    name, value = raw.split(":", 1)
    name = name.strip()
    value = value.strip()
    if not name or not value or "\r" in name or "\n" in name or "\r" in value or "\n" in value:
        raise ValueError("Header name and value must be non-empty single lines.")
    return name, value


def _should_skip_path(path: str) -> bool:
    return bool(SKIP_PATH_RE.search(path) or SKIP_PATH_CI_RE.search(path))


def run_checks(
    base_url: str,
    paths: list[str],
    user_a_header: tuple[str, str],
    user_b_header: tuple[str, str] | None,
    timeout_s: int = 10,
) -> dict[str, Any]:
    target = resolve_loopback_target(base_url)
    results: list[dict[str, Any]] = []
    skipped_paths: list[str] = []

    for raw_path in paths:
        path = raw_path.strip()
        if not path or path.startswith("#"):
            continue
        if _should_skip_path(path):
            skipped_paths.append(redact_path(path))
            results.append(
                {
                    "path": redact_path(path),
                    "verdict": "SKIPPED",
                    "next_step": "Skipped",
                    "user_a_status": None,
                    "user_b_status": None,
                    "signed_out_status": None,
                    "note": "Skipped logout/delete-like GET path for session safety.",
                }
            )
            continue

        res_a = send_loopback_get(target, path, auth_header=user_a_header, timeout_s=timeout_s)
        res_b = (
            send_loopback_get(target, path, auth_header=user_b_header, timeout_s=timeout_s)
            if user_b_header is not None
            else None
        )
        res_anon = send_loopback_get(target, path, auth_header=None, timeout_s=timeout_s)
        results.append(compare_endpoint(path, target.origin, res_a, res_b, res_anon, target.hostname))

    def _is_2xx(status: Any) -> bool:
        return isinstance(status, int) and 200 <= status < 300

    account_b_authenticated = True
    if user_b_header is not None:
        a_authed_rows = [
            r for r in results if _is_2xx(r["user_a_status"]) and not _is_2xx(r["signed_out_status"])
        ]
        b_authed_rows = [
            r for r in results if _is_2xx(r["user_b_status"]) and not _is_2xx(r["signed_out_status"])
        ]
        if a_authed_rows and not b_authed_rows:
            account_b_authenticated = False
            for row in results:
                if row["verdict"] == "REFUSED" and row["next_step"] == "OK":
                    row["verdict"] = "PARTIAL"
                    row["next_step"] = "Partial"
                    row["note"] = (
                        "Account B never got a 2xx that a signed-out visitor could not get "
                        "(header may be expired or wrong; include a private route Account B can open, "
                        "such as /api/me, to prove Account B is signed in)."
                    )

    rank = {"Check": 0, "Verify": 1, "Retry": 2, "Partial": 3, "OK": 4, "Skipped": 5}
    results.sort(key=lambda r: (rank.get(str(r["next_step"]), 9), str(r["path"])))
    return {
        "origin": target.origin,
        "method": "GET",
        "checked_count": len(results) - len(skipped_paths),
        "skipped_count": len(skipped_paths),
        "account_b_authenticated": account_b_authenticated,
        "results": results,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Two-account access check ({report['origin']})",
        "",
        f"- Method: `{report['method']}` only (loopback direct connection, no proxy, redirects refused)",
        f"- Paths checked: {report['checked_count']} (skipped: {report['skipped_count']})",
        "",
    ]
    if report.get("account_b_authenticated") is False:
        lines += [
            "**PARTIAL COVERAGE:** Account B never got a 2xx that a signed-out visitor could not get. "
            "A stale or wrong Account B header can make cross-account leaks look refused; "
            "include a private route Account B can open (such as `/api/me`) to confirm sign-in.",
            "",
        ]
    lines += [
        "Equal answers can be fine for public pages (such as health checks or public catalogs). "
        "Treat every flagged row as a lead and confirm in code whether the route holds private customer data.",
        "",
        "| Next step | Verdict | Path | Account A | Account B | Signed out | Note |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in report["results"]:
        path_cell = str(row["path"]).replace("|", "/")
        note_cell = str(row["note"]).replace("|", "/")
        a_st = "-" if row["user_a_status"] is None else str(row["user_a_status"])
        b_st = "-" if row["user_b_status"] is None else str(row["user_b_status"])
        u_st = "-" if row["signed_out_status"] is None else str(row["signed_out_status"])
        lines.append(
            f"| {row['next_step']} | {row['verdict']} | `{path_cell}` | {a_st} | {b_st} | {u_st} | {note_cell} |"
        )
    if not report["results"]:
        lines.append("| OK | NONE | - | - | - | - | No paths supplied. |")
    return "\n".join(lines) + "\n"


def _load_header(direct: str | None, env_name: str | None, label: str) -> tuple[str, str] | None:
    if direct and env_name:
        raise ValueError(f"Pass either --{label}-header or --{label}-header-env, not both.")
    raw = direct
    if env_name:
        raw = os.environ.get(env_name)
        if not raw:
            raise ValueError(f"Environment variable {env_name!r} is empty or not set.")
    return parse_header(raw) if raw else None


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare GET responses across Account A, Account B, and signed-out on a local loopback server."
    )
    parser.add_argument(
        "--base-url",
        required=True,
        help="Loopback server origin (http://127.0.0.1:PORT, http://localhost:PORT, or http://[::1]:PORT).",
    )
    parser.add_argument(
        "--paths",
        nargs="+",
        default=[],
        help="One or more GET paths to check (e.g. /api/me /api/invoices/101).",
    )
    parser.add_argument(
        "--paths-file",
        help="Optional text file with one GET path per line (# comments ignored).",
    )
    parser.add_argument(
        "--user-a-header",
        help="Account A auth header ('Cookie: ...' or 'Authorization: Bearer ...').",
    )
    parser.add_argument(
        "--user-a-header-env",
        help="Env var name holding Account A's auth header (load via `read -rs` to keep tokens out of shell history).",
    )
    parser.add_argument(
        "--user-b-header",
        help="Account B auth header ('Cookie: ...' or 'Authorization: Bearer ...').",
    )
    parser.add_argument(
        "--user-b-header-env",
        help="Env var name holding Account B's auth header.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=10,
        help="Per-request timeout in seconds (default: 10).",
    )
    parser.add_argument("--out", help="Optional path to write the Markdown report.")
    parser.add_argument("--json-out", help="Optional path to write the redacted JSON summary.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    paths = list(args.paths)
    if args.paths_file:
        try:
            text = Path(args.paths_file).read_text(encoding="utf-8")
        except OSError as exc:
            print(f"Error: could not read --paths-file: {exc}", file=sys.stderr)
            return 2
        paths.extend(line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#"))

    if not paths:
        print("Error: supply at least one path via --paths or --paths-file.", file=sys.stderr)
        return 2

    try:
        header_a = _load_header(args.user_a_header, args.user_a_header_env, "user-a")
        header_b = _load_header(args.user_b_header, args.user_b_header_env, "user-b")
        if header_a is None:
            raise ValueError("Account A header is required (--user-a-header or --user-a-header-env).")
        report = run_checks(
            base_url=args.base_url,
            paths=paths,
            user_a_header=header_a,
            user_b_header=header_b,
            timeout_s=args.timeout,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    md = render_markdown(report)
    if args.out:
        out_path = Path(args.out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        print(f"Wrote two-account report to {out_path}")
    else:
        print(md, end="")

    if args.json_out:
        json_path = Path(args.json_out).expanduser()
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
