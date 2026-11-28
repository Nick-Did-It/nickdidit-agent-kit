# Cache tax

By Nick (nickdidit).

Shows an estimate of how long Claude's prompt cache has left and how much cold cache rewrites have added this session. It measures observed usage and uses approximate rates. Your provider's billing determines the actual charge.

The display reads existing turn usage. Run `/keepwarm 90m` to opt into paid cache pings while the session is idle. Each ping sends the current conversation to Claude through the session's billing route. Use `/keepwarm off` to stop future pings. A run stops at its time limit, after two unsuccessful pings in a row, or after reaching the estimated spend threshold. An estimate can differ from a charge, and the threshold is checked after a ping returns.

Install in Claude Code:

```text
/plugin install cache-tax --marketplace Nick-Did-It/nickdidit-agent-kit
```
