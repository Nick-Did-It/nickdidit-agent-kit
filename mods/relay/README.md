# Relay

By Nick (nickdidit).

A toast appears when measured context first reaches 80k tokens and again at 150k. The thresholds are reminders to finish a coherent piece of work and carry the relevant facts into a fresh session.

Run `/relay` or `/relay focus on the failing integration test`. The command gathers a local Git snapshot and asks Claude to write a handoff note under `~/handoffs/`. Check the note and start a new session that reads it. Keep the note local if it contains private project details.

Install in Claude Code:

```text
/plugin install relay --marketplace Nick-Did-It/nickdidit-agent-kit
```
