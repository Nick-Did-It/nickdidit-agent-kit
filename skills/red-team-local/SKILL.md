---
name: red-team-local
description: Run offline security, exploit, cost-DoS, and pre-release leak audits on your own games, web apps, serverless workers, APIs, and public repos using official local Ollama models (Qwen 3.5 or Gemma 4) and static checks.
metadata:
  author: Nick
---

# Red team local

By Nick (nickdidit).

Adversarial self-audit workflow for indie builders checking their own games, web apps, APIs, and public repositories before release, using local open-weight models and zero paid security APIs.

## Official installs (verified sources only)

Install Ollama and open-weight models only from their official sites, package formulas, or official Ollama Library tags. Never clone unofficial wrapper repos or download unsigned binaries from third-party mirrors.

### 1. Install Ollama

- **macOS or Windows graphical installer (recommended):** download directly from [ollama.com/download](https://ollama.com/download). Official signed release builds and checksums are published at [github.com/ollama/ollama/releases](https://github.com/ollama/ollama/releases).
- **macOS via Homebrew** (official formula: [formulae.brew.sh/formula/ollama](https://formulae.brew.sh/formula/ollama)):
  ```bash
  brew install ollama
  brew services start ollama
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

Check each model's upstream licence before redistributing weights or commercial outputs. After finishing an audit, unload the model to free RAM (`ollama stop qwen3.5:9b`).

## Choose the audit lane

### Lane 1: local open-weight code and game/app triage

Use the zero-dependency local runner [tools/red-team-local/redteam_local.py](../../tools/red-team-local/README.md) on your own repository. It excludes `.git`, `node_modules`, build directories, symlinks, binaries, `.env` and key/database filenames, and any file matching common secret prefixes before sending code to loopback Ollama (`http://127.0.0.1:11434`).

1. Preview the sanitized bundle first so you verify every included and skipped file before running inference:
   ```bash
   python3 tools/red-team-local/redteam_local.py --repo /path/to/your-repo --stage triage --dry-run
   ```
2. Run a local `triage` pass for client and gameplay integrity (save-file, `localStorage`, and `IndexedDB` tampering, client-side authority bugs, RNG/clock trust, state-machine races, negative/overflow inputs, and leftover debug bypasses):
   ```bash
   python3 tools/red-team-local/redteam_local.py --repo /path/to/your-repo --stage triage --model qwen3.5:9b
   ```
3. Before a public demo, network feature, or release, run `--stage exploit` or `--stage full` (adding injection flaws, auth/session/WebSocket flaws, path traversal, upload abuse, and permissive CORS/CSP):
   ```bash
   python3 tools/red-team-local/redteam_local.py --repo /path/to/your-repo --stage full --model gemma4:12b --out redteam-report.md
   ```

Done when every reported finding cites a verified relative file path, line number, concrete local reproduction steps, and the smallest code fix, ending with a ranked top-3 fix order.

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

## Strict scope and safety rules

- Audit only repositories, local apps, and staging environments you own or have explicit written authorization to test. Never scan, probe, or attack third-party sites or external infrastructure.
- Keep `redteam_local.py` pointed at loopback (`127.0.0.1` / `localhost`) so private source code never leaves your machine.
- Red team finds and reproduces defects; fixes go through a clean branch, automated tests, and independent review ([docs/cross-model-review.md](../../docs/cross-model-review.md)).
