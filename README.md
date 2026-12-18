# nickdidit-agent-kit

Agent skills, zero-dependency utilities, plain-words technical guides, and optional Claude Code plugins by Nick (nickdidit, [Nick-Did-It](https://github.com/Nick-Did-It)).

Use the **skills**, **tools**, and **guides** with Claude Code, Codex, Gemini, or any agent harness that reads `SKILL.md` files. Use the **plugins (`mods/`)** if you run Claude Code with the mods API enabled.

## Agent skills

Keep skill folders flat under `~/.claude/skills/` (Claude Code) or `~/.agents/skills/` (Codex, Gemini, and other harnesses), or project-locally under `.claude/skills/` or `.agents/skills/`. Keep `catch-up`, `takeover`, and `modernize` together so they can reference one another.

### Session and branch hygiene

| Skill | Use it to |
| --- | --- |
| [catch-up](skills/catch-up/SKILL.md) | Verify a stale branch or PR against `origin`, drop obsolete work with safe handle-only cleanup, or rebase locally and return a 15-second ELI5. |
| [takeover](skills/takeover/SKILL.md) | Continue a named branch, worktree, pull request, or agent session with explicit dirty-work transfer and independent review. |
| [modernize](skills/modernize/SKILL.md) | Decide whether an old branch or PR should be rebased, reworked, or closed against the live base branch. |
| [overnight-render](skills/overnight-render/SKILL.md) | Keep an unattended macOS render or long local job alive with `caffeinate`, its own process group, log, and PID file. |

### Thinking and reframing

| Skill | Use it to |
| --- | --- |
| [reframe](skills/reframe/SKILL.md) | Translate plain-English ideas and raw spoken brain dumps into exact engineering terms, solved patterns, and a sharper build goal (light inline by default, full with verified links on `/reframe`). |
| [sharpen](skills/sharpen/SKILL.md) | Make a major spec or review deeper rather than bigger using four concrete evidence questions before rewriting the brief. |

### Creative-tech and frontend

| Skill | Use it to |
| --- | --- |
| [editorial-scroll](skills/editorial-scroll/SKILL.md) | Build no-box magazine scroll layouts with alternating full-bleed color bands, 1px hairlines, `overflow: clip` CSS `view()` motion, keyboard-safe reveals, and a 6-gate Playwright check. |

Invoke a skill by name, such as `/catch-up` or `/reframe` in Claude Code or `$catch-up` in Codex. [Claude Code skills](https://code.claude.com/docs/en/skills) · [Codex skills](https://developers.openai.com/codex/skills)

## Standalone tools

Zero third-party dependencies (Python 3.9+ stdlib or vanilla JS).

| Tool | What it does |
| --- | --- |
| [loose-ends](tools/loose-ends/README.md) | Read-only Markdown and skill hygiene scanner: finds orphan notes, open checklists/TODOs, superseded `vN/` folders, unmentioned skill reference files, and broken relative links. |
| [skill-lint](tools/skill-lint/README.md) | Validates `SKILL.md` YAML frontmatter, enforces a combined description byte budget so harnesses do not silently evict skills, and runs optional offline routing benchmarks. |
| [render-queue](tools/render-queue/README.md) | Standalone macOS `SIGSTOP`/`SIGCONT` queue that runs one heavy local render (`blender -b`, `ffmpeg`, `demucs`, browser/script renders) at a time while joining piped stages with `lsof`. |
| [knobs.js](tools/knobs/README.md) | 45-line drop-in live slider overlay for web animations, shaders, and prototypes with a **Copy changes** button (`speed: 1 -> 1.4`) to feed exact tuned values back to an agent. |

## Guides and plain-words cheat sheets

- [Blender in plain words](docs/blender-plain-words.md) — everyday visual, lighting, camera, and sound-reactive phrasing mapped to exact Blender 4.5/5.4 operators, nodes, and script notes.
- [Colab GPU and AI media in plain words](docs/colab-gpu-plain-words.md) — GPU cards (`T4`/`L4`/`G4`/`A100`/`H100`), `google-colab-cli` gotchas (`--timeout 0`), and commercial vs non-commercial open media weights.
- [One render at a time](docs/one-render-at-a-time.md) — architecture for keeping heavy local renders from crashing a 16 GB Apple Silicon Mac without blocking short previews.
- [Token thrift](docs/token-thrift.md) — keeping long agent sessions fast and economical.
- [Cross-model review](docs/cross-model-review.md) — running bounded, read-only independent reviews across model families.
- [Worktree handoff notes](docs/handoff-notes.md) — transferring live branches and background jobs cleanly between sessions.

## Optional Claude Code plugins (`mods/`)

These eight plugins use Claude Code's mods API for status lines, panes, toasts, and slash commands. Use a Claude Code build with the mods API enabled. [Claude Code mod setup](https://code.claude.com/docs/en/plugins/mods/create)

Install any plugin from inside Claude Code:

```text
/plugin install relay --marketplace Nick-Did-It/nickdidit-agent-kit
```

Or add the marketplace once and install by name:

```text
/plugin marketplace add Nick-Did-It/nickdidit-agent-kit
/plugin install riff@nickdidit-agent-kit
```

To test a plugin for one session from a local clone, run `claude --plugin-dir "$PWD/mods/riff"`. Validate manifests with `claude plugin validate mods/riff`.

| Plugin | What it does |
| --- | --- |
| [riff](mods/riff/README.md) | Pitches three contrasting creative directions (`Safe bet`, `Bold swing`, `Heart`) side by side in a live pane before building. |
| [relay](mods/relay/README.md) | Measures actual context size (`$.session.usage()`), warns at 160k and 220k tokens, and triggers a local handoff note with `/relay`. |
| [cache-tax](mods/cache-tax/README.md) | Shows prompt-cache warmth and estimated rewrite cost. Paid pings require an explicit `/keepwarm` duration. |
| [mem-gauge](mods/mem-gauge/README.md) | Shows swap, memory pressure, and agent process counts on macOS. |
| [git-plain](mods/git-plain/README.md) | Describes a Git checkout's local and tracking state in plain words. |
| [review-handoff](mods/review-handoff/README.md) | Saves a local diff and scope bundle for independent review. |
| [rules-watch](mods/rules-watch/README.md) | Checks editor writes against a private phrase list kept outside the repo. |
| [unslop-check](mods/unslop-check/README.md) | Flags common AI prose patterns in Markdown writes and pasted drafts. |

## Verification before pushing

Run all tool tests and the pre-push safety check:

```bash
python3 -m unittest discover -s tools/loose-ends
python3 -m unittest discover -s tools/skill-lint
python3 -m unittest discover -s tools/render-queue
python3 tools/skill-lint/skill_lint.py skills
./scripts/check-public.sh
```

`scripts/check-public.sh` scans tracked files and every added line in Git history for hardcoded home paths, private workspace paths, email addresses, secret patterns, non-noreply commit emails, and optional private terms in `~/.config/public-check-private.txt`.

## License and credits

Nick's original code, skills, tools, and guides use the [MIT license](LICENSE). Included MIT adaptations retain their upstream notices. See [CREDITS.md](CREDITS.md) for sources and changes.
