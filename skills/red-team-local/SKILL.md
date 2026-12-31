---
name: red-team-local
description: Run offline defensive security checkups on your own AI-built apps, games, APIs, and public repos using free local scanners (gitleaks, osv-scanner, semgrep), a loopback two-account check, and local Ollama models (Qwen 3.5 or Gemma 4).
metadata:
  author: Nick
---

# Red team local

By Nick (nickdidit).

Defensive self-audit workflow for builders checking their own AI-built web apps, games, APIs, and public repositories before launch, using free local scanners, a loopback two-account check, and local open-weight models.

## Official installs (verified sources only)

Install Ollama, open-weight models, and free scanners only from their official sites, package formulas, or official Ollama Library tags. Never clone unofficial wrapper repos or download unsigned binaries from third-party mirrors.

### 1. Install Ollama and optional free scanners

- **macOS or Windows graphical installer (recommended):** download directly from [ollama.com/download](https://ollama.com/download). Official signed release builds and checksums are published at [github.com/ollama/ollama/releases](https://github.com/ollama/ollama/releases).
- **macOS via Homebrew** (official formula: [formulae.brew.sh/formula/ollama](https://formulae.brew.sh/formula/ollama)):
  ```bash
  brew install ollama
  brew services start ollama
  brew install gitleaks osv-scanner semgrep
  ```
- **Linux official install script** (inspect the script at `https://ollama.com/install.sh` before running):
  ```bash
  curl -fsSL https://ollama.com/install.sh | sh
  ```
- **Windows PowerShell installer** (inspect `https://ollama.com/install.ps1` before running):
  ```powershell
  irm https://ollama.com/install.ps1 | iex
  ```

Verify the local loopback server (`http://127.0.0.1:11434`) is reachable with `ollama list`.

### 2. Pull an official open-weight model

Pull models directly through Ollama's official library so manifests and SHA-256 layer digests verify automatically:

- **Qwen 3.5** (official library: [ollama.com/library/qwen3.5](https://ollama.com/library/qwen3.5); upstream model cards and licences: [github.com/QwenLM/Qwen3.5](https://github.com/QwenLM/Qwen3.5) and [huggingface.co/Qwen](https://huggingface.co/Qwen)):
  - 16 GB RAM laptops: `ollama pull qwen3.5:9b`
  - 32 to 48 GB RAM workstations: `ollama pull qwen3.5:27b` or `ollama pull qwen3.5:35b`
- **Gemma 4** (official library: [ollama.com/library/gemma4](https://ollama.com/library/gemma4); upstream model cards and licences: [huggingface.co/google](https://huggingface.co/google)):
  - 16 GB RAM laptops: `ollama pull gemma4:12b`
  - 32 GB+ RAM workstations: `ollama pull gemma4:26b` or `ollama pull gemma4:31b`

Check each model's upstream licence before redistributing weights or commercial outputs. `redteam_local.py` defaults to `--keep-alive 0` so the model unloads after the call (or run `ollama stop qwen3.5:9b`).

## Choose the audit lane

### Lane 1: local scanners, two-account check, and open-weight code review

Use the zero-dependency runners in [tools/red-team-local/](../../tools/red-team-local/README.md) on your own repository and local dev server.

1. Preview the sanitized bundle first so you verify every included and skipped file before running inference:
   ```bash
   python3 tools/red-team-local/redteam_local.py --repo /path/to/your-repo --stage full --dry-run
   ```
2. Run the three free local scanners (`gitleaks`, offline `osv-scanner`, and offline `semgrep` with the bundled OWASP/CWE rules) and feed their leads into local Ollama:
   ```bash
   python3 tools/red-team-local/redteam_local.py --repo /path/to/your-repo --stage full --scanners --model qwen3.5:9b --out redteam-report.md
   ```
   Check the `Coverage Record` at the top of the report. `PARTIAL COVERAGE` means files were skipped or a scanner was missing or failed; treat that as unreviewed scope, not a clean bill of health. Pass `--osv-online` only if you want `osv-scanner` to query `osv.dev` with package names and versions (never source code).
3. On a local dev server (`127.0.0.1` / `localhost` / `::1`) with two test accounts, run the loopback GET-only access check to see whether Account B or a signed-out visitor can read Account A's records (read the test headers with `read -rs` so they stay out of shell history, then unset them):
   ```bash
   read -rs USER_A_COOKIE; export USER_A_COOKIE
   read -rs USER_B_COOKIE; export USER_B_COOKIE
   python3 tools/red-team-local/two_account_check.py \
     --base-url http://127.0.0.1:8787 \
     --paths /api/health /api/me /api/invoices/101 /api/admin/export \
     --user-a-header-env USER_A_COOKIE \
     --user-b-header-env USER_B_COOKIE
   unset USER_A_COOKIE USER_B_COOKIE
   ```

Done when every reported finding cites a verified relative file path, line number, why it matters, and the smallest code fix, ending with a ranked top-3 fix order and a complete Coverage Record.

### Lane 2: web, serverless worker, and API cost-DoS audit

Run before exposing any public web app, webhook, form endpoint, or serverless Worker (such as Cloudflare Workers or Durable Objects):

1. **Auth and headers:** verify request origin checks, session/token auth, webhook signature verification, strict CORS, and Content-Security-Policy headers. Confirm secrets live only in server env bindings, never in client bundles or git.
2. **Cost and DoS guardrails:** check per-IP and IPv6 `/64` rate limiting, strict request-body and upload size caps, bounded upstream fan-out, and explicit timeouts or abort cancellation on hung fetches and WebSockets so automated floods cannot drain metered tiers.
3. **Input boundaries:** check path traversal, SQL or template injection, XSS in user-supplied text/HTML, and untrusted file or audio uploads.

Done when every public endpoint has a pass or fail table across auth, rate limits, input bounds, and headers, with concrete fixes for each failure.

### Lane 3: public-release leak and prompt-injection check

Run before pushing to a public repository or connecting an agent to untrusted web pages or files:

1. Run `scripts/check-public.sh` (or scan both working tree and full git history) for API key prefixes (`sk-`, `AKIA`, `ghp_`, `github_pat_`, `AIza`), PEM private key headers, hardcoded local home paths, personal email addresses, and non-noreply commit author emails.
2. Check target repository visibility (`gh repo view --json visibility`) before pushing any branch so private history never lands on a public remote.
3. If your app or agent reads untrusted HTML, Markdown, filenames, or tool responses, test prompt-injection boundaries: verify untrusted text cannot trigger shell commands, read local secrets, post externally, or bypass human approval gates.

Done when history scans return zero leaks, remote visibility matches intent, and every untrusted-input boundary holds.

## Launch checklist for AI-built apps

Go through this with the owner before launch. Mark each line yes, no or not checked. "Not checked" is an honest answer; leave it in the report.

**Keys and settings**
- [ ] No key sits in the browser code, the repo or its history. If one ever did, replace it. Deleting the line is not enough.
- [ ] Live and test keys are different, and the test setup cannot reach live data.
- [ ] Each key can do only what the app needs, and has a spending limit where the provider offers one.

**Sign-in and data**
- [ ] The server checks who is asking on every request that reads or changes data. Hiding a button is not a check.
- [ ] Customer B gets a refusal when asking for customer A's record. Try it with two test accounts.
- [ ] Admin pages and admin actions both check the role on the server.
- [ ] Database access rules are switched on for every table that holds customer data.

**Outside access**
- [ ] Sign-in, sign-up, password reset, email sending and AI calls have rate limits.
- [ ] CORS lists your own sites. It does not allow every site together with credentials.
- [ ] Payment and other webhooks check the sender's signature before doing anything.
- [ ] Uploads have a size limit and a list of allowed types.
- [ ] If the app fetches an address a visitor types in, it refuses private and local addresses.

**Upkeep**
- [ ] Packages have no known serious problem today, and someone looks again every month.
- [ ] Logs hold no passwords, keys, sign-in tokens or full personal details.
- [ ] A backup exists, and someone has restored it once.

**If something goes wrong**
1. Stop the damage first. Replace the key, or switch off the feature.
2. Go back to the last good version if a release caused it.
3. Keep the logs. Do not wipe the server before you know what happened.
4. Write down the time, what you saw and what you changed.
5. Tell the people affected. If personal data may have been taken, ask a lawyer about the rules and deadlines where you and your customers are.

Fill in before launch: who can replace each key, who can roll back, and how to reach them.

You are done when every line has an answer, and every "no" has an owner and a date.

## Strict scope and safety rules

- Audit only repositories, local apps, and staging environments you own or have explicit written authorization to test. Never scan, probe, or attack third-party sites or external infrastructure.
- Keep `redteam_local.py` and `two_account_check.py` pointed at loopback (`127.0.0.1`, `localhost`, `::1`) so private source code and test requests never leave your machine.
- Red team finds and reproduces defects; fixes go through a clean branch, automated tests, and independent review ([docs/cross-model-review.md](../../docs/cross-model-review.md)).
