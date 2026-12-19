---
name: brain-audit
description: Run a read-only multi-agent workspace health, privacy, token-churn, disk, and memory-graduation audit. Use when checking repo drift, stale worktrees, MCP bloat, skill prompt budgets, Python shadowing, or trapped auto-memories.
metadata:
  author: Nick
---

# Brain audit

By Nick (nickdidit).

Four-part maintenance sweep for a multi-agent workspace (Claude Code, Codex, Gemini, or any setup that reads `SKILL.md` files). Run read-only first, present a compact findings table, and wait for explicit approval before deleting files, pruning memories, or changing configs.

## 1. Git, worktrees, and public-push safety

1. List open branches, active worktrees, and dirty trees (`git status -sb`, `git worktree list`, and `gh pr list` when using GitHub).
2. Flag merged or abandoned worktrees older than 7 days, dirty worktrees holding stranded edits, and tracked binary files over 1 MB (`git ls-files` size check).
3. Before pushing to any public repository, verify repository visibility (`gh repo view --json visibility`) and run a pre-push leak check (`scripts/check-public.sh` if present, or scan tracked files and commit history for hardcoded home paths, private email addresses, non-noreply commit authors, and secret token prefixes).

## 2. Prompt budgets, token churn, and MCP hygiene

1. Check active skill metadata against Turn-0 context limits using [skill-lint](../../tools/skill-lint/README.md):
   ```bash
   python3 tools/skill-lint/skill_lint.py skills
   ```
   Keep active skill descriptions at or under 280 characters each and 18,000 bytes combined so agent runners do not silently evict skills at session start. Move narrow sub-skills behind a parent router when the manifest grows past budget.
2. Inspect configured MCP servers across your local agent settings (`~/.claude.json`, `~/.codex/config.toml`, `~/.gemini/` or project `.mcp.json`) and flag duplicate servers that load the same tool schemas twice.
3. Check background hooks or memory-capture plugins for silent LLM token burn. Keep passive search and task state separate from always-on background summarizers when quota matters.
4. Confirm long-session handoff habits match [docs/token-thrift.md](../../docs/token-thrift.md) (relay at a clean commit or gate before context fills and prompt-cache misses spike).

## 3. Disk space and runtime environment

1. Check free disk space (`df -h .`) and identify large reproducible build outputs, old render sequences, or temp caches. Never delete browser test binaries (such as Playwright Chromium caches), live app libraries, final deliverables, or Trash without explicit approval.
2. Check your active Python and Node runtimes (`which python3`, `python3 --version`, `which node`, `node --version`). On macOS, a Homebrew upgrade can link a newer `python@3.x` ahead of the Python that holds your installed packages and break repo scripts with `ModuleNotFoundError`. If Homebrew shadowed your working Python, propose `brew unlink python@<version>` rather than reinstalling packages blindly.
3. When archiving or moving reusable project assets, keep descriptive filenames, record moved paths in the project `README.md`, and search locally before re-downloading copies.

## 4. Broken links and cross-agent memory graduation

1. Run [loose-ends](../../tools/loose-ends/README.md) to catch broken relative Markdown links, orphan notes, superseded `vN/` folders, and unmentioned skill reference files:
   ```bash
   python3 tools/loose-ends/loose_ends.py
   ```
2. Check tool-specific auto-memory folders (such as `~/.claude/projects/*/memory/` or `~/.codex/memories/`) for durable engineering rules, gotchas, or verified fixes that only one agent remembers. Propose graduating those lessons into shared repository docs (`AGENTS.md`, `docs/`, or the owning skill) so every model sees them.

## Output and boundaries

Return a four-row findings summary (Git and privacy, Tokens and MCP, Disk and runtime, Links and memory) followed by ranked next fixes. Make no file deletions, remote pushes, config rewrites, or memory prunes without the user's explicit yes.
