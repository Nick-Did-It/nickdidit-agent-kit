# Memory gauge

By Nick (nickdidit).

Shows macOS memory pressure, free memory, swap, and the number of Claude and Codex processes. It samples local system commands every 30 seconds. Under pressure it can flag helpers that appear left over from an ended session.

Run `/free` to list processes with the most compressed memory. The command displays a read-only list. Use macOS Activity Monitor to inspect a process you want to close.

Install in Claude Code:

```text
/plugin install mem-gauge --marketplace Nick-Did-It/nickdidit-agent-kit
```
