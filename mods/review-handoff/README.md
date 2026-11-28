# Review handoff

By Nick (nickdidit).

Run `/review-handoff <scope in your own words>` inside a Git worktree. It saves the branch, head, status, commits and tracked diffs in a private temporary directory. It uses the merge base with the default branch it finds locally. Confirm that the reported base fits the task. The status lists untracked paths so you can inspect required files separately.

Read the file before sharing it with a reviewer: it includes uncommitted changes to tracked files, so a key pasted into a tracked config file would be in it. Copy it to a lasting location if you need to keep it. The [cross-model review guide](../../docs/cross-model-review.md) describes what to ask the reviewer.

Install in Claude Code:

```text
/plugin install review-handoff --marketplace Nick-Did-It/nickdidit-agent-kit
```
