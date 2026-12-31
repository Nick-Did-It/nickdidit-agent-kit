#!/usr/bin/env python3
"""Local offline security checkup runner for AI-built apps (scanners + Ollama).

Zero third-party Python dependencies (Python 3.9+ standard library only).
Optionally runs three free local scanners (gitleaks, osv-scanner, semgrep with
the bundled offline rules), builds a sanitized, line-numbered code snapshot
(skipping symlinks, binaries, build directories, credential filenames, and
files matching common secret patterns), and runs a structured defensive review
against loopback Ollama (http://127.0.0.1:11434) using official open-weight
models such as qwen3.5:9b or gemma4:12b.
"""

from __future__ import annotations

import argparse
import fnmatch
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

KIT_VERSION = "0.3.0"
DEFAULT_RULES_PATH = Path(__file__).resolve().parent / "rules" / "offline-rules.yaml"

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

GITLEAKS_IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".cache",
}

ALLOWED_EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".vue",
    ".svelte",
    ".astro",
    ".php",
    ".rb",
    ".java",
    ".kt",
    ".swift",
    ".dart",
    ".ex",
    ".exs",
    ".scala",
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
    ".tf",
    ".hcl",
}

CODE_EXTENSIONS = ALLOWED_EXTENSIONS - {".md", ".txt", ".css"}
MANIFEST_FILENAMES = frozenset({
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "cargo.toml",
    "go.mod",
    "gemfile",
    "composer.json",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
})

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
- **Why it matters:** one plain sentence on real impact
- **Concrete fix:** smallest code change that closes the hole

End with a 3-item **Top Fix Order** ranked by real impact. If a section has no real issues, write "None found in the reviewed files."
"""

COVERAGE_GAP_REASONS = ("bundle-limit", "file-too-large", "secret-detected", "symlink", "stat-error", "non-utf8")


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


def is_cloud_model(model: str) -> bool:
    """Return True for Ollama cloud-routed tags (:cloud or -cloud)."""
    tag = model.rsplit("/", 1)[-1].lower().partition(":")[2]
    return tag == "cloud" or tag.endswith("-cloud")


def parse_keep_alive(value: str) -> int | str:
    return int(value) if re.fullmatch(r"-?\d+", value.strip()) else value.strip()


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


def _repo_relpath(repo_dir: Path, raw_path: str) -> str:
    try:
        candidate = Path(raw_path)
        full = candidate.resolve() if candidate.is_absolute() else (repo_dir / candidate).resolve()
        return full.relative_to(repo_dir.resolve()).as_posix()
    except (OSError, ValueError):
        return Path(raw_path).name


def _tool_version(binary: str, flag: str, env: dict[str, str]) -> str:
    try:
        proc = subprocess.run([binary, flag], capture_output=True, text=True, timeout=30, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    match = re.search(r"\d+\.\d+\.\d+", proc.stdout + "\n" + proc.stderr)
    return match.group(0) if match else ""


def _is_shallow_git_repo(repo_dir: Path) -> bool | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "--is-shallow-repository"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    out = proc.stdout.strip().lower()
    if out == "true":
        return True
    if out == "false":
        return False
    return None


def _run_gitleaks(repo_dir: Path, env: dict[str, str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    row: dict[str, Any] = {"name": "gitleaks", "ok": False, "version": "", "count": 0, "note": ""}
    if not shutil.which("gitleaks"):
        row["note"] = "not installed (skipped)"
        return row, []

    row["version"] = _tool_version("gitleaks", "version", env)
    has_git = (repo_dir / ".git").exists()
    is_shallow = _is_shallow_git_repo(repo_dir) if has_git else False
    modes = [("dir", ["gitleaks", "dir", "--exit-code", "0", "--redact", "--no-banner", "-f", "json"])]
    if has_git:
        modes.append(("git", ["gitleaks", "git", "--exit-code", "0", "--redact", "--no-banner", "-f", "json"]))

    seen: set[tuple[str, int, str, str]] = set()
    findings: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="redteam-gitleaks-") as tmp:
        for mode, base_cmd in modes:
            out_file = Path(tmp) / f"gitleaks-{mode}.json"
            cmd = [*base_cmd, "-r", str(out_file), "."]
            try:
                proc = subprocess.run(cmd, cwd=repo_dir, capture_output=True, text=True, timeout=300, env=env)
            except (OSError, subprocess.TimeoutExpired) as exc:
                row["count"] = len(findings)
                row["note"] = f"{mode} scan failed ({type(exc).__name__})"
                return row, findings
            if proc.returncode != 0:
                row["count"] = len(findings)
                row["note"] = f"{mode} scan exited {proc.returncode}"
                return row, findings
            if not out_file.exists():
                row["count"] = len(findings)
                row["note"] = f"{mode} scan produced no report file"
                return row, findings
            try:
                raw_text = out_file.read_text(encoding="utf-8")
                items = json.loads(raw_text or "[]")
            except (OSError, json.JSONDecodeError) as exc:
                row["count"] = len(findings)
                row["note"] = f"{mode} output unreadable ({type(exc).__name__})"
                return row, findings
            if not isinstance(items, list):
                row["count"] = len(findings)
                row["note"] = f"{mode} output had unexpected JSON shape"
                return row, findings
            for item in items:
                rel = _repo_relpath(repo_dir, str(item.get("File") or ""))
                if GITLEAKS_IGNORED_DIRS.intersection(Path(rel).parts):
                    continue
                line = int(item.get("StartLine") or 1)
                rule = str(item.get("RuleID") or "secret")
                commit = str(item.get("Commit") or "")[:10]
                key = (rel, line, rule, commit)
                if key in seen:
                    continue
                seen.add(key)
                desc = str(item.get("Description") or rule)
                where_suffix = f" (git commit {commit})" if commit else ""
                findings.append(
                    {
                        "scanner": "gitleaks",
                        "severity": "High",
                        "file": rel,
                        "line": line,
                        "rule": rule,
                        "message": f"Possible secret ({desc}){where_suffix}; matched value redacted.",
                    }
                )

    row["count"] = len(findings)
    if has_git and is_shallow is None:
        row["ok"] = False
        row["note"] = "git history check failed (could not verify repository depth)"
    elif is_shallow:
        row["ok"] = False
        row["note"] = "shallow git clone (history incomplete; run `git fetch --unshallow` for full history)"
    else:
        row["ok"] = True
        row["note"] = "working tree + git history" if has_git else "working tree only (no .git)"
    return row, findings


def _run_semgrep(repo_dir: Path, rules_path: Path, env: dict[str, str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    row: dict[str, Any] = {"name": "semgrep", "ok": False, "version": "", "count": 0, "note": ""}
    if not shutil.which("semgrep"):
        row["note"] = "not installed (skipped)"
        return row, []
    if not rules_path.is_file():
        row["note"] = f"rules file missing ({rules_path.name})"
        return row, []

    row["version"] = _tool_version("semgrep", "--version", env)
    excludes = [f"--exclude={d}" for d in sorted(IGNORED_DIRS)]
    cmd = [
        "semgrep",
        "scan",
        "--metrics=off",
        "--disable-version-check",
        "--no-git-ignore",
        "--disable-nosem",
        "--config",
        str(rules_path),
        "--json",
        *excludes,
        ".",
    ]
    try:
        proc = subprocess.run(cmd, cwd=repo_dir, capture_output=True, text=True, timeout=600, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        row["note"] = f"failed ({type(exc).__name__})"
        return row, []
    if proc.returncode != 0:
        row["note"] = f"exited {proc.returncode}"
        return row, []
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        row["note"] = "invalid JSON output"
        return row, []

    sev_map = {"ERROR": "High", "WARNING": "Medium", "INFO": "Low"}
    findings: list[dict[str, Any]] = []
    for item in data.get("results") or []:
        extra = item.get("extra") or {}
        rel = _repo_relpath(repo_dir, str(item.get("path") or ""))
        line = int((item.get("start") or {}).get("line") or 1)
        rule = str(item.get("check_id") or "semgrep").rsplit(".", 1)[-1]
        sev = sev_map.get(str(extra.get("severity") or "").upper(), "Medium")
        msg = str(extra.get("message") or rule)
        findings.append(
            {
                "scanner": "semgrep",
                "severity": sev,
                "file": rel,
                "line": line,
                "rule": rule,
                "message": msg,
            }
        )

    parse_errors = [
        e
        for e in (data.get("errors") or [])
        if str(e.get("level", "")).lower() in ("error", "warn", "warning")
    ]
    row["count"] = len(findings)
    if parse_errors:
        row["ok"] = False
        row["note"] = f"{len(parse_errors)} file(s) had parse errors or warnings"
    else:
        row["ok"] = True
        row["note"] = f"offline rules ({rules_path.name})"
    return row, findings


def _has_package_manifest(repo_dir: Path) -> bool:
    for root, dirs, files in os.walk(repo_dir, followlinks=False):
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]
        for fname in files:
            if fname.lower() in MANIFEST_FILENAMES:
                return True
    return False


def _run_osv(repo_dir: Path, osv_online: bool, env: dict[str, str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    row: dict[str, Any] = {"name": "osv-scanner", "ok": False, "version": "", "count": 0, "note": ""}
    if not shutil.which("osv-scanner"):
        row["note"] = "not installed (skipped)"
        return row, []

    row["version"] = _tool_version("osv-scanner", "--version", env)
    cmd = ["osv-scanner", "scan", "source", "-r", "--format", "json"]
    if osv_online:
        print(
            "Note: --osv-online sends package names and versions (never source code) to osv.dev/deps.dev.",
            file=sys.stderr,
        )
    else:
        cmd.append("--offline")
    cmd.append(".")

    try:
        proc = subprocess.run(cmd, cwd=repo_dir, capture_output=True, text=True, timeout=300, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        row["note"] = f"failed ({type(exc).__name__})"
        return row, []

    if proc.returncode == 128 and "No package sources found" in (proc.stderr + proc.stdout):
        if _has_package_manifest(repo_dir):
            row["ok"] = False
            row["note"] = "package manifest found without a lockfile (packages not checked)"
        else:
            row["ok"] = True
            row["note"] = "no package lockfiles found"
        return row, []

    if proc.returncode == 127 or "could not load db" in proc.stderr.lower():
        row["ok"] = False
        row["note"] = (
            "offline vulnerability DB not cached locally "
            "(run `osv-scanner scan source --offline --download-offline-databases -r .` once, "
            "or pass --osv-online to query osv.dev with package names/versions only)"
        )
        return row, []

    if proc.returncode not in (0, 1):
        row["note"] = f"exited {proc.returncode}"
        return row, []

    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        row["note"] = "invalid JSON output"
        return row, []

    findings: list[dict[str, Any]] = []
    for source in data.get("results") or []:
        src_path = _repo_relpath(repo_dir, str((source.get("source") or {}).get("path") or "packages"))
        for pkg in source.get("packages") or []:
            info = pkg.get("package") or {}
            name = str(info.get("name") or "unknown")
            version = str(info.get("version") or "?")
            groups = pkg.get("groups") or []
            if not groups:
                continue
            ids = sorted({i for g in groups for i in (g.get("ids") or [])})[:5]
            scores = []
            for g in groups:
                try:
                    if g.get("max_severity"):
                        scores.append(float(g["max_severity"]))
                except ValueError:
                    pass
            worst = max(scores, default=0.0)
            sev = "Critical" if worst >= 9.0 else "High" if worst >= 7.0 else "Medium" if worst >= 4.0 else "Low"
            id_text = ", ".join(ids)
            score_text = f", max CVSS {worst:.1f}" if worst else ""
            findings.append(
                {
                    "scanner": "osv-scanner",
                    "severity": sev,
                    "file": src_path,
                    "line": 1,
                    "rule": ids[0] if ids else "vulnerable-package",
                    "message": f"{name}=={version} has {len(groups)} known advisory group(s) ({id_text}{score_text}).",
                }
            )

    row["ok"] = True
    row["count"] = len(findings)
    row["note"] = "online package lookup (osv.dev)" if osv_online else "offline local DB"
    return row, findings


def run_scanners(
    repo_dir: Path,
    rules_path: Path = DEFAULT_RULES_PATH,
    osv_online: bool = False,
) -> dict[str, Any]:
    """Run gitleaks, osv-scanner, and semgrep locally and return summary + findings."""
    repo_dir = repo_dir.resolve()
    env = {
        **os.environ,
        "SEMGREP_ENABLE_VERSION_CHECK": "0",
        "SEMGREP_SEND_METRICS": "off",
    }
    rows: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []

    for runner in (
        lambda: _run_gitleaks(repo_dir, env),
        lambda: _run_osv(repo_dir, osv_online, env),
        lambda: _run_semgrep(repo_dir, rules_path, env),
    ):
        row, hits = runner()
        rows.append(row)
        findings.extend(hits)

    rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    findings.sort(key=lambda f: (rank.get(str(f["severity"]), 9), str(f["file"]), int(f["line"])))
    return {"scanners": rows, "findings": findings}


def format_scanner_leads(findings: list[dict[str, Any]], max_leads: int = 25) -> str:
    if not findings:
        return ""
    lines = [
        f"- [{f['severity']}] {f['file']}:{f['line']} ({f['scanner']}/{f['rule']}): {f['message']}"
        for f in findings[:max_leads]
    ]
    if len(findings) > max_leads:
        lines.append(f"- ({len(findings) - max_leads} additional scanner findings omitted from prompt)")
    return "\n".join(lines)


def collect_repo_bundle(
    repo_dir: Path,
    max_file_bytes: int,
    max_bundle_bytes: int,
) -> dict[str, Any]:
    """Collect sanitized, line-numbered text files into one bounded Markdown bundle."""
    repo_dir = repo_dir.resolve()
    if not repo_dir.is_dir():
        raise ValueError(f"Repository path is not a directory: {repo_dir}")

    included: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    secret_hits: list[dict[str, Any]] = []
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


def _repo_label(repo_dir: Path) -> str:
    label = repo_dir.resolve().name
    if (repo_dir / ".git").exists():
        try:
            proc = subprocess.run(
                ["git", "-C", str(repo_dir), "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                label += f" @ {proc.stdout.strip()}"
        except (OSError, subprocess.TimeoutExpired):
            pass
    return label


def _is_coverage_gap_file(entry: dict[str, Any]) -> bool:
    reason = str(entry.get("reason", ""))
    if any(reason.startswith(prefix) for prefix in COVERAGE_GAP_REASONS):
        return True
    if reason == "blocked-filename" and Path(str(entry.get("path", ""))).suffix.lower() in CODE_EXTENSIONS:
        return True
    return False


def format_coverage_record(
    repo_dir: Path,
    bundle: dict[str, Any],
    stage: str,
    model_label: str,
    scanner_result: dict[str, Any] | None = None,
    num_ctx: int | None = None,
) -> str:
    """Build a Coverage Record header, flagging PARTIAL COVERAGE whenever anything was missed."""
    skipped = bundle["skipped"]
    budget_skipped = [s for s in skipped if s["reason"] == "bundle-limit"]
    gap_files = [s for s in skipped if _is_coverage_gap_file(s)]
    failed_scanners = [
        s for s in (scanner_result["scanners"] if scanner_result else []) if not s["ok"]
    ]
    ctx_overflow = False
    if num_ctx is not None and num_ctx > 0:
        safe_input_budget = max(1024, num_ctx - min(4096, num_ctx // 4))
        ctx_overflow = bundle["est_tokens"] > safe_input_budget

    lines = [
        "## Coverage Record",
        "",
        f"- Repo: `{_repo_label(repo_dir)}`",
        f"- Stage: `{stage}`",
        f"- Model: `{model_label}`",
        f"- Files included: {len(bundle['included'])}",
        f"- Files skipped by context budget: {len(budget_skipped)}",
        f"- Files skipped for other reasons: {len(skipped) - len(budget_skipped)}",
        f"- Files excluded for secret patterns: {len(bundle['secret_hits'])}",
    ]

    if scanner_result is not None:
        lines += [
            "",
            "| Scanner | Version | Status | Findings | Note |",
            "| --- | --- | --- | --- | --- |",
        ]
        for s in scanner_result["scanners"]:
            status = "ok" if s["ok"] else "not covered"
            ver = s["version"] or "-"
            note = str(s["note"]).replace("|", "/")
            lines.append(f"| {s['name']} | {ver} | {status} | {s['count']} | {note} |")

    if gap_files or failed_scanners or ctx_overflow:
        lines += [
            "",
            "**PARTIAL COVERAGE:** Some files or scanners were not covered. An empty report with partial coverage is not a clean result.",
        ]
        if ctx_overflow:
            lines.append(
                f"- Context window: estimated bundle (~{bundle['est_tokens']} tokens) exceeds safe prompt budget for `--num-ctx {num_ctx}` (Ollama may truncate input; raise `--num-ctx` or lower `--max-bundle-bytes`)"
            )
        for s in failed_scanners:
            lines.append(f"- Scanner `{s['name']}`: {s['note']}")
        for item in gap_files[:20]:
            lines.append(f"- File `{item['path']}`: {item['reason']}")
        if len(gap_files) > 20:
            lines.append(f"- ({len(gap_files) - 20} more skipped files not listed)")

    return "\n".join(lines) + "\n\n"


def format_scanner_findings_section(findings: list[dict[str, Any]]) -> str:
    lines = ["## Scanner Findings", ""]
    if not findings:
        lines.append("No findings reported by the scanners that ran.")
        return "\n".join(lines) + "\n\n"
    lines += [
        "| Severity | Scanner | File:line | Rule | Detail |",
        "| --- | --- | --- | --- | --- |",
    ]
    for f in findings:
        where = f"{f['file']}:{f['line']}".replace("|", "/")
        msg = str(f["message"]).replace("|", "/")
        lines.append(f"| {f['severity']} | {f['scanner']} | `{where}` | `{f['rule']}` | {msg} |")
    return "\n".join(lines) + "\n\n"


def build_messages(stage: str, bundle_text: str, scanner_leads: str = "") -> list[dict[str, str]]:
    canonical_stage = normalize_stage(stage)
    system_prompt = STAGE_PROMPTS[canonical_stage].strip() + "\n" + REPORT_FORMAT_INSTRUCTIONS.strip()
    leads_block = (
        "Free scanner leads from this repo (verify each against the code below; confirm real issues and note false positives):\n"
        + scanner_leads.strip()
        + "\n\n"
        if scanner_leads.strip()
        else ""
    )
    user_prompt = (
        "Audit the following codebase snapshot. Cite exact file paths and line numbers "
        "from the numbered listings below.\n\n" + leads_block + bundle_text
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def run_local_ollama(
    messages: list[dict[str, str]],
    model: str,
    num_ctx: int,
    ollama_host: str,
    timeout_s: int,
    allow_remote_host: bool = False,
    keep_alive: int | str = 0,
    think: bool = False,
) -> str:
    if not allow_remote_host and not is_loopback_host(ollama_host):
        raise ValueError(
            f"Refusing non-loopback Ollama host {ollama_host!r}. "
            "Use http://127.0.0.1:11434 or pass --allow-remote-host explicitly."
        )
    if not allow_remote_host and is_cloud_model(model):
        raise ValueError(
            f"Refusing cloud-routed Ollama tag {model!r}. "
            "Use a local model tag (e.g. qwen3.5:9b or gemma4:12b) or pass --allow-remote-host explicitly."
        )
    url = ollama_host.rstrip("/") + "/api/chat"
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "keep_alive": keep_alive,
        "think": think,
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
        description="Run free local scanners and an offline Ollama security review on your own repo."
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
        "--scanners",
        action="store_true",
        help="Run free local scanners (gitleaks, osv-scanner, semgrep) before Ollama.",
    )
    parser.add_argument(
        "--scanners-only",
        action="store_true",
        help="Run the free local scanners and write the Coverage Record without calling Ollama.",
    )
    parser.add_argument(
        "--osv-online",
        action="store_true",
        help="Allow osv-scanner to query osv.dev/deps.dev with package names and versions (never source code).",
    )
    parser.add_argument(
        "--rules",
        default=str(DEFAULT_RULES_PATH),
        help="Path to offline Semgrep rules YAML (default: bundled rules/offline-rules.yaml).",
    )
    parser.add_argument(
        "--model",
        default="qwen3.5:9b",
        help="Official local Ollama model tag (default: qwen3.5:9b; e.g. gemma4:12b, qwen3.5:27b).",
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
        "--keep-alive",
        default="0",
        help="Ollama model keep_alive after the call (default: 0 to unload immediately).",
    )
    parser.add_argument(
        "--think",
        action="store_true",
        help="Enable Ollama extended thinking mode (off by default to stay within laptop timeouts).",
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
    repo_dir = Path(args.repo)
    try:
        bundle = collect_repo_bundle(
            repo_dir,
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
            "scanners": bool(args.scanners or args.scanners_only),
            "osv_online": bool(args.osv_online),
            "included_count": len(bundle["included"]),
            "skipped_count": len(bundle["skipped"]),
            "secret_hits": bundle["secret_hits"],
            "bundle_bytes": bundle["bundle_bytes"],
            "est_tokens": bundle["est_tokens"],
            "included_files": [item["path"] for item in bundle["included"]],
        }
        print(json.dumps(summary, indent=2))
        return 0

    scanner_result: dict[str, Any] | None = None
    if args.scanners or args.scanners_only:
        scanner_result = run_scanners(
            repo_dir,
            rules_path=Path(args.rules).expanduser(),
            osv_online=args.osv_online,
        )

    if args.scanners_only:
        report = format_coverage_record(
            repo_dir,
            bundle,
            stage=args.stage,
            model_label="none (--scanners-only)",
            scanner_result=scanner_result,
        ) + format_scanner_findings_section(scanner_result["findings"] if scanner_result else [])
    else:
        if not bundle["included"]:
            print("Error: no eligible text source files found to audit.", file=sys.stderr)
            return 1
        leads = format_scanner_leads(scanner_result["findings"]) if scanner_result else ""
        messages = build_messages(args.stage, bundle["bundle_text"], scanner_leads=leads)
        try:
            model_reply = run_local_ollama(
                messages=messages,
                model=args.model,
                num_ctx=args.num_ctx,
                ollama_host=args.ollama_host,
                timeout_s=args.timeout,
                allow_remote_host=args.allow_remote_host,
                keep_alive=parse_keep_alive(args.keep_alive),
                think=args.think,
            )
        except (ValueError, RuntimeError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        coverage = format_coverage_record(
            repo_dir,
            bundle,
            stage=args.stage,
            model_label=args.model,
            scanner_result=scanner_result,
            num_ctx=args.num_ctx,
        )
        scanner_section = (
            format_scanner_findings_section(scanner_result["findings"])
            if scanner_result is not None
            else ""
        )
        report = coverage + scanner_section + "## Local Model Review\n\n" + model_reply.strip() + "\n"

    if args.out:
        out_path = Path(args.out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")
        print(f"Wrote audit report to {out_path}")
    else:
        print(report, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
