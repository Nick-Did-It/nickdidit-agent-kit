# red-team-local

Zero-dependency Python 3.9+ utility that collects a sanitized, line-numbered code snapshot of your own local repository and runs an offline security or exploit audit against local [Ollama](https://ollama.com/download).

## Official installs

Install Ollama and open-weight models only from official sources:

- **Ollama installers:** [ollama.com/download](https://ollama.com/download) (macOS, Windows, Linux) or [github.com/ollama/ollama/releases](https://github.com/ollama/ollama/releases).
- **macOS Homebrew** ([formulae.brew.sh/formula/ollama](https://formulae.brew.sh/formula/ollama)): `brew install ollama && brew services start ollama`.
- **Official model pulls:**
  - Qwen 3.5 ([ollama.com/library/qwen3.5](https://ollama.com/library/qwen3.5)): `ollama pull qwen3.5:9b` (16 GB RAM) or `ollama pull qwen3.5:27b` (32 GB+ RAM).
  - Gemma 4 ([ollama.com/library/gemma4](https://ollama.com/library/gemma4)): `ollama pull gemma4:12b` (16 GB RAM) or `ollama pull gemma4:26b` (32 GB+ RAM).

## Usage

Preview which files are included or skipped (zero network or model calls):

```bash
python3 tools/red-team-local/redteam_local.py --repo /path/to/your-repo --stage triage --dry-run
```

Run an offline triage or full audit locally:

```bash
python3 tools/red-team-local/redteam_local.py --repo /path/to/your-repo --stage triage --model qwen3.5:9b
python3 tools/red-team-local/redteam_local.py --repo /path/to/your-repo --stage full --model gemma4:12b --out report.md
```

## Built-in safety guards

- Refuses non-loopback `--ollama-host` URLs unless `--allow-remote-host` is explicitly passed.
- Skips symlinks, hidden and build directories (`.git`, `node_modules`, `.venv`, `dist`, `build`, engine caches), binary files, blocked filenames (`.env*`, `*secret*`, `*.key`, `*.pem`, `*.sqlite*`), and any file matching common API key or private key patterns (never prints matched secret values).
- Unload the model after auditing with `ollama stop <model>`.

## Tests

```bash
python3 -m unittest discover -s tools/red-team-local
```
