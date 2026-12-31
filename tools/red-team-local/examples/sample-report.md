# Sample report

This is real output from the kit, run on the small demo app in [`examples/demo-app/`](demo-app/). The app is made up, and it has mistakes on purpose. No client or real user is involved.

Command 1 (code scanners + local model):
```bash
python3 tools/red-team-local/redteam_local.py --repo tools/red-team-local/examples/demo-app --stage full --scanners --osv-online --model qwen3.5:9b --num-ctx 8192
```

Command 2 (loopback two-account check while `examples/demo-app/app.py --port 8787` is running):
```bash
read -rs USER_A_COOKIE; export USER_A_COOKIE
read -rs USER_B_COOKIE; export USER_B_COOKIE
python3 tools/red-team-local/two_account_check.py \
  --base-url http://127.0.0.1:8787 \
  --paths /api/health /api/me /api/invoices/101 /api/admin/export /api/logout \
  --user-a-header-env USER_A_COOKIE \
  --user-b-header-env USER_B_COOKIE
unset USER_A_COOKIE USER_B_COOKIE
```

Kit version: v0.3.0. Date: 2026-12-31. Scanners found: gitleaks 8.30.1, osv-scanner 2.8.0 (with `--osv-online` for the public demo `requirements.txt`), semgrep 1.190.0. Model: `qwen3.5:9b`.

---

## Output from `redteam_local.py`

## Coverage Record

- Repo: `demo-app`
- Stage: `full`
- Model: `qwen3.5:9b`
- Files included: 3
- Files skipped by context budget: 0
- Files skipped for other reasons: 0
- Files excluded for secret patterns: 0

| Scanner | Version | Status | Findings | Note |
| --- | --- | --- | --- | --- |
| gitleaks | 8.30.1 | ok | 0 | working tree only (no .git) |
| osv-scanner | 2.8.0 | ok | 1 | online package lookup (osv.dev) |
| semgrep | 1.190.0 | ok | 2 | offline rules (offline-rules.yaml) |

## Scanner Findings

| Severity | Scanner | File:line | Rule | Detail |
| --- | --- | --- | --- | --- |
| High | semgrep | `app.py:24` | `cwe-798-hardcoded-secret-fallback` | Secret uses a hardcoded fallback or a public browser environment prefix (CWE-798). Fail closed when required secrets are missing. |
| High | semgrep | `app.py:120` | `cwe-089-sql-interpolation-py` | SQL query built with string interpolation or concatenation (CWE-89). Use parameterized queries. |
| High | osv-scanner | `requirements.txt:1` | `GHSA-2xpw-w6gg-jr37` | urllib3==1.26.4 has 11 known advisory group(s) (GHSA-2xpw-w6gg-jr37, GHSA-34jh-p97f-mpxf, GHSA-38jv-5279-wg99, GHSA-8988-9cw3-xx77, GHSA-g4mx-q9vg-27p4, max CVSS 8.9). |

## Local Model Review

# Security & Integrity Audit Report

## A. Client and Gameplay Integrity
**None found in the reviewed files.**
*Reasoning:* The provided codebase is a server-side Python HTTP demo (`app.py`) with no client-side logic, game state management, or progression systems to audit. It uses an in-memory SQLite database for testing only.

## B. Application, API, and Network Security

### Finding 1: SQL Injection via String Interpolation
- **Severity:** Critical
- **Where:** `app.py`:120–123 (specifically line 121)
- **Why it matters:** The search query is constructed using f-string interpolation with user input (`term`), allowing attackers to inject arbitrary SQL commands and bypass the `owner_id` filter or extract data from other tables.
- **Concrete fix:** Replace the interpolated string with a parameterized query:
  ```python
  rows = db.execute(
      "SELECT id, title, total_cents FROM invoices WHERE owner_id = ? AND title LIKE ?",
      (user['id'], f"%{term}%")
  ).fetchall()
  ```

### Finding 2: Hardcoded Secret Fallback
- **Severity:** High
- **Where:** `app.py`:24
- **Why it matters:** The code falls back to a hardcoded string (`"demo-signing-secret-do-not-use"`) if the environment variable is missing. In any non-demo deployment, this exposes session tokens to forgery if the secret is not explicitly set.
- **Concrete fix:** Fail closed by raising an error or returning `None` instead of using the fallback:
  ```python
  SESSION_SECRET = os.environ.get("SESSION_SECRET")
  if not SESSION_SECRET:
      raise RuntimeError("SESSION_SECRET environment variable is required.")
  ```

### Finding 3: Outdated Dependency with Known Vulnerabilities
- **Severity:** High
- **Where:** `requirements.txt`:1
- **Why it matters:** `urllib3==1.26.4` contains multiple known vulnerabilities (including CVEs for buffer overflows and denial of service) that could be exploited if this dependency is used in production or transitively pulled by other packages.
- **Concrete fix:** Update the version to a patched release (e.g., `urllib3>=1.26.15` or preferably `urllib3>=2.0.0`).

### False Positive Verification
- **Scanner Claim:** `app.py:24` flagged for CWE-798 hard-coded secret fallback.
  - **Status:** **Confirmed.** The code explicitly uses a hardcoded fallback string when the env var is missing, which matches the scanner's logic for "hardcoded fallback or public browser prefix."
- **Scanner Claim:** `app.py:120` flagged for CWE-89 SQL interpolation.
  - **Status:** **Confirmed.** Line 121 constructs the SQL query using an f-string containing the user-provided `term` variable directly inside the string literal.

---

## Top Fix Order

1.  **Fix SQL Injection (`app.py`:121)**
    *   **Impact:** Prevents complete database compromise and data exfiltration. This is the most immediate critical risk.
2.  **Update `urllib3` (`requirements.txt`)**
    *   **Impact:** Mitigates known remote code execution and DoS vulnerabilities in the dependency chain.
3.  **Remove Hardcoded Secret Fallback (`app.py`:24)**
    *   **Impact:** Ensures session integrity in production environments where the secret must be strictly enforced via configuration.

---

## Output from `two_account_check.py`

# Two-account access check (http://127.0.0.1:8787)

- Method: `GET` only (loopback direct connection, no proxy, redirects refused)
- Paths checked: 4 (skipped: 1)

Equal answers can be fine for public pages (such as health checks or public catalogs). Treat every flagged row as a lead and confirm in code whether the route holds private customer data.

| Next step | Verdict | Path | Account A | Account B | Signed out | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Check | OPEN-WITHOUT-AUTH | `/api/admin/export` | 200 | 200 | 200 | Signed-out GET returned HTTP 200 with matching data (overlap 1.0); confirm whether this route is intentionally public. Account B returned HTTP 200 with the same data as Account A (overlap 1.0); verify owner check if this is private. |
| Check | OPEN-WITHOUT-AUTH | `/api/health` | 200 | 200 | 200 | Signed-out GET returned HTTP 200 with matching data (overlap 1.0); confirm whether this route is intentionally public. Account B returned HTTP 200 with the same data as Account A (overlap 1.0); verify owner check if this is private. |
| Check | POSSIBLE-IDOR | `/api/invoices/101` | 200 | 200 | 401 | Account B returned HTTP 200 with the same data as Account A (overlap 1.0); verify owner check if this is private. |
| Verify | CHECK-SCOPE | `/api/me` | 200 | 200 | 401 | Account B returned HTTP 200 with different data (overlap 0.0); typical for own-profile routes, confirm owner scoping. |
| Skipped | SKIPPED | `/api/logout` | - | - | - | Skipped logout/delete-like GET path for session safety. |

---

## What it missed

The demo app has 6 planted mistakes. Together, the kit found 5 and missed 1. It also flagged `/api/health`, which is public on purpose.

| Planted mistake | File and line | Found by |
| --- | --- | --- |
| Hardcoded session signing secret fallback | `app.py:24` | `semgrep`, `qwen3.5:9b` |
| SQL string interpolation in `/api/search` | `app.py:120` | `semgrep`, `qwen3.5:9b` |
| Outdated dependency (`urllib3==1.26.4`) | `requirements.txt:1` | `osv-scanner`, `qwen3.5:9b` |
| Missing owner check (IDOR) on `/api/invoices/<id>` | `app.py:107` | `two_account_check.py` (missed by `qwen3.5:9b`) |
| Missing auth and role check on `/api/admin/export` | `app.py:126` | `two_account_check.py` (missed by `qwen3.5:9b`) |
| No rate limiting on `POST /api/login` | `app.py:132` | Missed (checked manually with the launch checklist in `SKILL.md`) |

Notes on limits:
- `DEMO_USERS` in `app.py:26` is an in-memory test login fixture with plain-text passwords for Alice and Bob (not a real user database). In a real app, store salted password hashes (`argon2` or `scrypt`), which neither the scanners nor the 9B model flagged here.
- `qwen3.5:9b` described the `urllib3` findings as "buffer overflows" and "remote code execution" and suggested `>=1.26.15`, which overstates the actual advisories and stops short of newer patched releases. Always check the advisory IDs from `osv-scanner` directly instead of trusting a small model's summary.
