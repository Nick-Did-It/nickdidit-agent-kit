# Token thrift

A long session can carry a large conversation into each request. Cached input can cost less than a fresh cache write. Check the provider's usage breakdown before estimating what a session costs.

- Start a fresh session when the remaining work fits in a short handoff. Carry the goal, decisions, current revision, results and next step. In Claude Code, [relay](../mods/relay/README.md) gives you a reminder as context grows.
- Read the relevant part of a log with `tail` or `rg`. For a long job, use the completion event when your host provides one.
- Reopen a file when it changed, when you need exact wording, or when the current context lacks a fact you need.
- Give a separate reviewer the scope, base, diff and known checks. Use the smallest model that can do the job. Check the model and billing route before starting a new session or scheduled task.
