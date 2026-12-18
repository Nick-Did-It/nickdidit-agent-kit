# relay

Claude Code plugin for tracking real context growth and handing long sessions off to a fresh thread.

## What it does

- Reads the thread's actual context size via `$.session.usage()` (falling back to turn usage only if unavailable) so multi-tool turns do not inflate token counts.
- Shows a toast and adds one short model nudge when context reaches `160k` and `220k` tokens per turn. Thresholds are high enough to preserve warm prompt caches on normal tasks.
- Nudges away from `cat` on full log files and `sleep`/`while` polling loops on renders.
- Adds `/relay [focus]`, which snapshots Git state, creates `~/handoffs/`, starts a turn to write a structured Markdown handoff note under 120 lines, and retries automatically on the next message if a restart interrupts the write.

## Install

```text
/plugin install relay --marketplace Nick-Did-It/nickdidit-agent-kit
```
