---
name: takeover
description: Take over a named pull request, branch, worktree, or agent session and finish the original task.
disable-model-invocation: true
metadata:
  author: Nick
---

# Takeover

Adapted by Nick (nickdidit) from [Theo Browne's tstack takeover](https://github.com/t3dotgg/tstack/tree/11e37a74d0a6868c121cd0910ab2b3bd9873b92a/skills/takeover). The original [MIT notice](LICENSE) applies.

1. Read the named source, original request, later corrections, review findings, and diff. Write the current goal in one sentence. For a pull request, record its base, head SHA, and host state.
2. Inventory the source checkout with `git worktree list`, `git status --short`, `git diff`, and `git diff --cached`. Inspect required untracked files separately. Account for each dirty path and commit.
3. Confirm the source agent has stopped using the branch before relying on its state. Start a new branch at the recorded source head in a separate worktree. Keep the source checkout intact. If you need its uncommitted work, preserve staged and unstaged tracked changes with binary-capable patches and copy the required untracked files. Verify the transferred paths and credit their origin. Continue in place only when the user asks and the checkout is free.
4. If the base moved, use the [modernize procedure](../modernize/SKILL.md) before changing behavior. Stay with the original goal. Recheck the source head and status before handoff.
5. Run checks through the feature's normal entry point. Record what they prove and any inherited claims you could not verify. Follow the repository's independent review rules for new changes.
6. Keep original author metadata and existing co-author trailers. Link the source in the PR or handoff. Record the final branch, SHA, checks, review, and remaining decision. Use the user's and repo's approval rules for any push, new PR, merge, close, or spending.

## Changes by Nick

The adaptation requires a named target, a checkout inventory, a single owner per branch, a verified transfer of dirty work, and a separate review of the new changes.
