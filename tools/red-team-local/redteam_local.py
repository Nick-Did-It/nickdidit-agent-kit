#!/usr/bin/env python3
"""Local offline red-team code auditor powered by official Ollama.

Zero third-party dependencies (Python 3.9+ standard library only).
Builds a sanitized, line-numbered code bundle of a local repository (skipping
symlinks, binaries, build directories, credential filenames, and files matching
common secret patterns) and runs a structured defensive security audit against
loopback Ollama (http://127.0.0.1:11434) using official open-weight models
such as qwen3.5:9b or gemma4:12b.
"""

from __future__ import annotations

import argparse
import fnmatch
import ipaddress
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "dist",
    "build",
    "out",
    ".next",
    ".cache",
    "Binaries",
    "Intermediate",
    "Saved",
    "DerivedDataCache",
    ".godot",
    "Library",
    "Temp",
    "Obj",
    "Logs",
}

BLOCKED_NAME_PATTERNS = (
    ".env",
    ".env.*",
    "*secret*",
    "*credential*",
    "*token*",
    "*.key",
    "*.pem",
    "*.p12",
    "*.pfx",
    "*.keystore",
    "id_rsa*",
    "id_ed25519*",
    "*.sqlite*",
    "*.db",
)

ALLOWED_EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
    ".gd",
    ".cs",
    ".cpp",
    ".cc",
    ".c",
    ".h",
    ".hpp",
    ".rs",
    ".go",
    ".lua",
    ".glsl",
    ".wgsl",
    ".hlsl",
    ".html",
    ".css",
    ".sql",
    ".sh",
    ".md",
    ".txt",
    ".verse",
    ".ini",
    ".cfg",
}

SECRET_REGEXES = (
    ("OpenAI/Stripe-style secret key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("Stripe live/test key", re.compile(r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{16,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub classic token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("PEM private key block", re.compile(r"-{5}BEGIN [A-Z0-9 ]*PRIVATE KEY-{5}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
)

STAGE_PROMPTS = {
    "triage": """You are a local security and integrity auditor reviewing the repository owner's own source code with explicit authorization.

Focus on TRIAGE (client integrity, state bugs, and local tampering):
1. Save-file, localStorage, IndexedDB, or config tampering (unlocking items or levels, score or currency manipulation, progression bypass).
2. Client-side authority bugs (trusting client clocks, client-calculated RNG or scores, hidden state readable in memory or client bundles).
3. State-machine and edge-case breaks (race conditions, double-claims, negative values, soft-locks, NaN or integer overflow bugs).
4. Accidental leaks in client bundles (debug flags, admin bypasses, hardcoded internal URLs or notes).""",
    "deep": """You are a local application security auditor reviewing the repository owner's own source code with explicit authorization.

Focus on DEEP DEFENSIVE AUDIT (network, server, input, and resource abuse vectors):
1. Injection flaws (XSS/DOM injection in web UI, SQL/NoSQL injection, command injection, unsafe eval or deserialization).
2. Auth, session, WebSocket, and API flaws (IDOR, missing ownership checks, replay attacks, unauthenticated admin or write endpoints).
3. Input and cost/DoS abuse (missing rate limits or IPv6 /64 bucketing, oversized payloads, unbounded file or audio uploads, hung fetches/sockets, path traversal, zip slip).
4. Secrets, CORS, CSP, and permissions (permissive CORS, missing CSP, sensitive data in logs or error responses).""",
    "full": """You are a local security and integrity auditor reviewing the repository owner's own source code with explicit authorization before release.

Audit BOTH layers:
A. Client and gameplay integrity (save/state tampering, client-side trust, RNG/score/progression bypass, double-claims, soft-locks, debug backdoors).
B. Application, API, and network security (injection, auth/API/WebSocket abuse, replay/rate-limit and cost-DoS gaps, file/upload abuse, path traversal, CORS/CSP, leaked secrets).""",
}

STAGE_ALIASES = {
    "exploit": "deep",
}

REPORT_FORMAT_INSTRUCTIONS = """
Return a concise, concrete Markdown report using ONLY evidence from the provided files. Never invent file paths or line numbers.
For each finding, include:
- **Severity:** Critical | High | Medium | Low
- **Where:** exact relative path and symbol or line range
- **How to verify:** step-by-step local reproduction input
- **Concrete fix:** smallest code change that closes the hole

End with a 3-item **Top Fix Order** ranked by real impact. If a section has no real issues, write "None found in the reviewed files."
"""


def normalize_stage(stage: str) -> str:
    return STAGE_ALIASES.get(stage, stage)


def is_blocked_name(filename: str) -> bool:
    lower = filename.lower()
    return any(fnmatch.fnmatch(lower, pat) for pat in BLOCKED_NAME_PATTERNS)


def scan_for_secrets(text: str) -> list[str]:
    """Return rule labels for any secret patterns matched. Never return matched text."""
    return [label for label, pattern in SECRET_REGEXES if pattern.search(text)]


def is_loopback_host(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class _RedirectRefused(urllib.error.URLError):
    """Raised when the Ollama endpoint answers with an HTTP redirect."""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect so a request can never leave the host it was aimed at."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise _RedirectRefused(f"refused HTTP {code} redirect from {req.full_url}")


def build_ollama_opener(url: str) -> urllib.request.OpenerDirector:
    """Opener that refuses redirects and skips system HTTP proxies for loopback hosts."""
    handlers: list = [_NoRedirectHandler()]
    if is_loopback_host(url):
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def collect_repo_bundle(
    repo_dir: Path,
    max_file_bytes: int,
    max_bundle_bytes: int,
) -> dict:
    """Collect sanitized, line-numbered text files into one bounded Markdown bundle."""
    repo_dir = repo_dir.resolve()
    if not repo_dir.is_dir():
        raise ValueError(f"Repository path is not a directory: {repo_dir}")

    included: list[dict] = []
    skipped: list[dict] = []
    secret_hits: list[dict] = []
    chunks: list[str] = []
    total_bytes = 0

    for root, dirs, files in os.walk(repo_dir, followlinks=False):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in IGNORED_DIRS
            and not d.startswith(".")
            and not (Path(root) / d).is_symlink()
        )
        for fname in sorted(files):
            fpath = Path(root) / fname
            rel = fpath.relative_to(repo_dir).as_posix()

            if fpath.is_symlink():
                skipped.append({"path": rel, "reason": "symlink"})
                continue

            if is_blocked_name(fname):
                skipped.append({"path": rel, "reason": "blocked-filename"})
                continue

            if fpath.suffix.lower() not in ALLOWED_EXTENSIONS:
                skipped.append({"path": rel, "reason": "extension"})
                continue

            try:
                size = fpath.stat().st_size
            except OSError:
                skipped.append({"path": rel, "reason": "stat-error"})
                continue

            if size == 0:
                continue
            if size > max_file_bytes:
                skipped.append({"path": rel, "reason": f"file-too-large ({size} B)"})
                continue

            try:
                raw = fpath.read_bytes()
                if b"\x00" in raw:
                    skipped.append({"path": rel, "reason": "binary-nul"})
                    continue
                text = raw.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                skipped.append({"path": rel, "reason": "non-utf8"})
                continue

            hits = scan_for_secrets(text)
            if hits:
                secret_hits.append({"path": rel, "matches": hits})
                skipped.append({"path": rel, "reason": f"secret-detected ({', '.join(hits)})"})
                continue

            numbered = "\n".join(f"{i}: {line}" for i, line in enumerate(text.splitlines(), 1))
            block = f"### FILE: {rel}\n```\n{numbered}\n```\n\n"
            block_bytes = len(block.encode("utf-8"))
            if total_bytes + block_bytes > max_bundle_bytes:
                skipped.append({"path": rel, "reason": "bundle-limit"})
                continue

            chunks.append(block)
            total_bytes += block_bytes
            included.append({"path": rel, "bytes": size})

    bundle_text = "".join(chunks)
    return {
        "repo": str(repo_dir),
        "included": included,
        "skipped": skipped,
        "secret_hits": secret_hits,
        "bundle_bytes": total_bytes,
        "est_tokens": max(1, total_bytes // 4),
        "bundle_text": bundle_text,
    }


def build_messages(stage: str, bundle_text: str) -> list[dict]:
    canonical_stage = normalize_stage(stage)
    system_prompt = STAGE_PROMPTS[canonical_stage].strip() + "\n" + REPORT_FORMAT_INSTRUCTIONS.strip()
    user_prompt = (
        "Audit the following codebase snapshot. Cite exact file paths and line numbers "
        "from the numbered listings below.\n\n" + bundle_text
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def run_local_ollama(
    messages: list[dict],
    model: str,
    num_ctx: int,
    ollama_host: str,
    timeout_s: int,
    allow_remote_host: bool = False,
) -> str:
    if not allow_remote_host and not is_loopback_host(ollama_host):
        raise ValueError(
            f"Refusing non-loopback Ollama host {ollama_host!r}. "
            "Use http://127.0.0.1:11434 or pass --allow-remote-host explicitly."
        )
    url = ollama_host.rstrip("/") + "/api/chat"
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "num_ctx": num_ctx,
            "temperature": 0.2,
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with build_ollama_opener(url).open(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except _RedirectRefused as exc:
        raise RuntimeError(
            f"Ollama at {url} answered with a redirect, which is refused. "
            f"Point --ollama-host at the Ollama server itself. Details: {exc}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Could not reach Ollama at {url}. Start it with `ollama serve` (or "
            f"`brew services start ollama` on macOS) and pull `{model}` with "
            f"`ollama pull {model}`. Details: {exc}"
        ) from exc
    return data["message"]["content"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sanitize a local repo snapshot and run an offline security audit via Ollama."
    )
    parser.add_argument("--repo", required=True, help="Path to your local repository to audit.")
    parser.add_argument(
        "--stage",
        choices=tuple(STAGE_PROMPTS.keys()) + tuple(STAGE_ALIASES.keys()),
        metavar="{triage,deep,full}",
        default="triage",
        help="Audit scope: triage (client/state), deep (network/API/DoS), or full (both).",
    )
    parser.add_argument(
        "--model",
        default="qwen3.5:9b",
        help="Official Ollama model tag (default: qwen3.5:9b; e.g. gemma4:12b, qwen3.5:27b).",
    )
    parser.add_argument(
        "--ollama-host",
        default="http://127.0.0.1:11434",
        help="Local Ollama API base URL (default: http://127.0.0.1:11434).",
    )
    parser.add_argument(
        "--allow-remote-host",
        action="store_true",
        help="Explicitly allow sending the sanitized bundle to a non-loopback Ollama host.",
    )
    parser.add_argument(
        "--num-ctx",
        type=int,
        default=32768,
        help="Context window passed to Ollama (default: 32768).",
    )
    parser.add_argument(
        "--max-file-bytes",
        type=int,
        default=60_000,
        help="Skip single files larger than this byte count (default: 60000).",
    )
    parser.add_argument(
        "--max-bundle-bytes",
        type=int,
        default=180_000,
        help="Maximum total bundle size in bytes (default: 180000).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="HTTP timeout in seconds for the Ollama response (default: 600).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print included/skipped files and bundle size without calling Ollama.",
    )
    parser.add_argument("--out", help="Optional path to save the Markdown audit report.")
    args = parser.parse_args(argv)
    args.stage = normalize_stage(args.stage)
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        bundle = collect_repo_bundle(
            Path(args.repo),
            max_file_bytes=args.max_file_bytes,
            max_bundle_bytes=args.max_bundle_bytes,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if bundle["secret_hits"]:
        print(
            f"Warning: skipped {len(bundle['secret_hits'])} file(s) containing secret patterns "
            "(matched values hidden):",
            file=sys.stderr,
        )
        for hit in bundle["secret_hits"]:
            print(f"  - {hit['path']}: {', '.join(hit['matches'])}", file=sys.stderr)

    if args.dry_run:
        summary = {
            "repo": bundle["repo"],
            "stage": args.stage,
            "model": args.model,
            "included_count": len(bundle["included"]),
            "skipped_count": len(bundle["skipped"]),
            "secret_hits": bundle["secret_hits"],
            "bundle_bytes": bundle["bundle_bytes"],
            "est_tokens": bundle["est_tokens"],
            "included_files": [item["path"] for item in bundle["included"]],
        }
        print(json.dumps(summary, indent=2))
        return 0

    if not bundle["included"]:
        print("Error: no eligible text source files found to audit.", file=sys.stderr)
        return 1

    messages = build_messages(args.stage, bundle["bundle_text"])
    try:
        report = run_local_ollama(
            messages=messages,
            model=args.model,
            num_ctx=args.num_ctx,
            ollama_host=args.ollama_host,
            timeout_s=args.timeout,
            allow_remote_host=args.allow_remote_host,
        )
    except (ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.out:
        out_path = Path(args.out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report + "\n", encoding="utf-8")
        print(f"Wrote audit report to {out_path}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
