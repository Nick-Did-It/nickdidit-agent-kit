# red-team-local

A security checkup you run on your own app, on your own computer, before you launch it.

I made it for people shipping AI-built apps with Cursor, Lovable, Claude Code or something similar. Your code stays on your machine. The scanners are free, and the review step uses a local model through [Ollama](https://ollama.com/download).

## What it checks

| Check | Question it answers | Runs with |
| --- | --- | --- |
| Leaked keys | Did a payment, database or AI key end up in the code or its history? | gitleaks |
| Outdated packages | Does the app use a package version with a known problem? | osv-scanner |
| Risky code | Does text from a visitor reach a command, a query or a page unchecked? | semgrep, with the rules in this folder |
| Two accounts | Can customer B open customer A's records by changing a number in the address? | `two_account_check.py` |
| Review | Which of those results matter in this app? | a local model |

The kit skips a missing scanner, and the report says so. It does not install scanners for you.

## What it does not do

- It does not prove an app is safe. It finds problems in what it covers, and the report lists what it did not cover.
- It does not touch a live site. The two-account check only talks to `127.0.0.1`, `localhost` and `::1`, and refuses anything else.
- It does not attack anything. It reads code and compares answers from your own local server.
- The model can be wrong in both directions. Check a finding in the code before you change anything.

## Before you start

Use it only on code you own or have written permission to test. Use test accounts and made-up data.

## Reading the report

Every finding gives the file, the line, why it matters and the smallest fix. Start at the top, fix one, then run it again.

`PARTIAL COVERAGE` means the kit skipped some files, or a scanner was missing or failed. The list under it says which ones. An empty report with partial coverage is not a clean result.

See [a sample report](examples/sample-report.md), made by running the kit on the small demo app in this folder.

## Official installs

Install Ollama, models, and scanners only from official sources:

- **Ollama installers:** [ollama.com/download](https://ollama.com/download) (macOS, Windows, Linux) or [github.com/ollama/ollama/releases](https://github.com/ollama/ollama/releases).
- **macOS Homebrew** ([formulae.brew.sh/formula/ollama](https://formulae.brew.sh/formula/ollama)):
  ```bash
  brew install ollama
  brew services start ollama
  ```
- **Official model pulls:**
  - Qwen 3.5 ([ollama.com/library/qwen3.5](https://ollama.com/library/qwen3.5)): `ollama pull qwen3.5:9b` (16 GB RAM) or `ollama pull qwen3.5:27b` (32 GB+ RAM).
  - Gemma 4 ([ollama.com/library/gemma4](https://ollama.com/library/gemma4)): `ollama pull gemma4:12b` (16 GB RAM) or `ollama pull gemma4:26b` (32 GB+ RAM).
- **Optional free scanners (macOS Homebrew):**
  ```bash
  brew install gitleaks osv-scanner semgrep
  ```

### Privacy note for `osv-scanner` and `semgrep`

- **`semgrep`** always runs offline with `--metrics=off --disable-version-check` and uses only the bundled rules in [`rules/offline-rules.yaml`](rules/offline-rules.yaml) (no registry packs, no telemetry).
- **`osv-scanner`** runs with `--offline` by default so nothing leaves your machine. If no local vulnerability database is cached yet, the report flags `PARTIAL COVERAGE` and gives two choices: download the local databases once (`osv-scanner scan source --offline --download-offline-databases -r .`) to stay offline, or pass `--osv-online` explicitly (which warns before running and sends only package names and versions, never source code, to `osv.dev` / `deps.dev`).

## Usage

Preview which files are included or skipped (zero network or model calls):

```bash
python3 tools/red-team-local/redteam_local.py --repo /path/to/your-repo --stage full --dry-run
```

Run the three free scanners first (no Ollama needed):

```bash
python3 tools/red-team-local/redteam_local.py --repo /path/to/your-repo --stage full --scanners-only
```

Run the free scanners and pass their leads to local Ollama (unloads the model automatically with `--keep-alive 0`):

```bash
python3 tools/red-team-local/redteam_local.py --repo /path/to/your-repo --stage full --scanners --model qwen3.5:9b --out report.md
```

Run the loopback two-account check against your own local dev server (GET only; read the test headers with `read -rs` so they stay out of shell history, then unset them afterward):

```bash
read -rs USER_A_COOKIE; export USER_A_COOKIE
read -rs USER_B_COOKIE; export USER_B_COOKIE
python3 tools/red-team-local/two_account_check.py \
  --base-url http://127.0.0.1:8787 \
  --paths /api/health /api/me /api/invoices/101 /api/admin/export \
  --user-a-header-env USER_A_COOKIE \
  --user-b-header-env USER_B_COOKIE \
  --out two-account-report.md
unset USER_A_COOKIE USER_B_COOKIE
```

Try the kit on the included local demo fixture (broken on purpose, binds to `127.0.0.1` only):

```bash
python3 tools/red-team-local/examples/demo-app/app.py --port 8787
```

## Built-in safety guards

- `redteam_local.py` refuses non-loopback `--ollama-host` URLs and cloud-routed Ollama tags (`:cloud` / `-cloud`) unless `--allow-remote-host` is explicitly passed, refuses HTTP redirects, ignores system HTTP proxies on loopback, and skips symlinks, `.env*`, key/database filenames, and files matching common secret patterns without printing matched values.
- `two_account_check.py` resolves the target hostname once, verifies every resolved address is loopback (`127.0.0.1`, `::1`), connects directly to that IP with no environment proxy, refuses HTTP redirects, sends `GET` only, skips logout/delete-like paths, and never prints or writes cookies, auth headers, or response bodies.

## Tests

```bash
python3 -m unittest discover -s tools/red-team-local
```

Want a person to check it before launch? I do a [pre-launch security pass](https://nickdidit.net/security/) and send a plain report first.
