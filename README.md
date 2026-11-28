# nickdidit-agent-kit

Claude Code plugins, skills, and workflow guides by Nick (nickdidit, [Nick-Did-It](https://github.com/Nick-Did-It)). Use this kit to track prompt cache cost, keep long sessions lean, take over existing branches, and prepare diffs for independent review.

## Install Claude Code plugins

These seven plugins use Claude Code's mods API for status lines, toasts, and slash commands. Use a Claude Code build with the mods API enabled. [Claude Code mod setup](https://code.claude.com/docs/en/plugins/mods/create)

Install any plugin in one step from inside Claude Code:

```text
/plugin install cache-tax --marketplace Nick-Did-It/nickdidit-agent-kit
```

Or add the marketplace once and install by name:

```text
/plugin marketplace add Nick-Did-It/nickdidit-agent-kit
/plugin install cache-tax@nickdidit-agent-kit
```

Replace `cache-tax` with any plugin name below. To test one plugin for a single session from a local clone, run `claude --plugin-dir "$PWD/mods/relay"`. To check a manifest locally, run `claude plugin validate mods/relay`.

| Plugin | What it does |
| --- | --- |
| [cache-tax](mods/cache-tax/README.md) | Shows cache lifetime and estimated rewrite cost. Paid pings require an explicit `/keepwarm` duration. |
| [relay](mods/relay/README.md) | Gives context-size reminders and prepares a handoff note. |
| [mem-gauge](mods/mem-gauge/README.md) | Shows swap, memory pressure, and agent process counts on macOS. |
| [git-plain](mods/git-plain/README.md) | Describes a Git checkout's local and tracking state. |
| [review-handoff](mods/review-handoff/README.md) | Saves a local diff and scope bundle for review. Read it before sharing: it includes uncommitted changes to tracked files. |
| [rules-watch](mods/rules-watch/README.md) | Checks editor writes against a list you keep outside the repo. |
| [unslop-check](mods/unslop-check/README.md) | Flags common prose patterns in Markdown writes and pasted drafts. |

The plugins use Claude Code's runtime. Codex can use the skills and guides below.

## Install skills

| Skill | Use it to |
| --- | --- |
| [Overnight render](skills/overnight-render/SKILL.md) | Keep an unattended macOS job running with a log and a process ID for that run. |
| [Takeover](skills/takeover/SKILL.md) | Continue a named branch, worktree, pull request, or agent session. |
| [Modernize](skills/modernize/SKILL.md) | Decide whether an old branch should be rebased, reworked, or closed. |

For Claude Code, copy the three folders under `skills/` into `~/.claude/skills/`. For Codex, copy them into `~/.agents/skills/`. Keep the folders together so takeover can find modernize. You can also place them in a single repo under `.claude/skills/` or `.agents/skills/`. If a skill with the same name is already installed, compare the folders before replacing it.

Invoke a skill by name, such as `/takeover` in Claude Code or `$takeover` in Codex. [Claude Code skills](https://code.claude.com/docs/en/skills) · [Codex skills](https://developers.openai.com/codex/skills)

## Guides

- [Token thrift](docs/token-thrift.md)
- [Cross-model review](docs/cross-model-review.md)
- [Worktree handoff notes](docs/handoff-notes.md)

## Before pushing updates

Run `./scripts/check-public.sh` before pushing changes. The script checks tracked files and every line added in history for hardcoded home paths, private config paths, email addresses, and common secret patterns, checks that commit emails are GitHub noreply addresses, and optionally checks against a private word list kept outside the repository at `~/.config/public-check-private.txt`.

Nick's code and text use the [MIT license](LICENSE). The two tstack adaptations retain Theo Browne's MIT notice. See [credits](CREDITS.md) for sources and changes.
