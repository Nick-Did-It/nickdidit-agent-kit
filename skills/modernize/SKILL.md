---
name: modernize
description: Decide whether a named pull request or branch still fits the current base before rebasing it.
disable-model-invocation: true
metadata:
  author: Nick
---

# Modernize

Adapted by Nick (nickdidit) from [Theo Browne's tstack modernize](https://github.com/t3dotgg/tstack/tree/11e37a74d0a6868c121cd0910ab2b3bd9873b92a/skills/modernize). The original [MIT notice](LICENSE) applies.

1. Fetch the actual base and head remotes. Record the target's head SHA, base ref, merge base, status, checks, and reviews. Leave dirty work with its owner. Use a separate local branch and worktree at the recorded head.
2. Read the request, pull request discussion, full diff, and changes on the base since the merge base. Check for a replacement in landed work and open branches. Check whether callers, schemas, or repository rules changed. State the smallest goal that still matters.
3. Pick a disposition.

   - **MODERNIZE** when the goal and implementation still fit. Continue to step 4.
   - **REWORK** when the goal still fits but the current design would restore obsolete behavior or create a second implementation. Explain the smallest rework and carry it out only if the user requested it.
   - **CLOSE** when current code already covers the goal or the goal no longer matters. Cite the evidence. Closing requires permission.

4. Rebase the separate branch on the fetched base. Resolve conflicts against the task's intent and current behavior. Compare the old and new series with `git range-diff`. Read the final diff and run checks against the normal entry points. Follow the repo's review rules for conflict resolutions and rework.
5. Report the disposition, head SHA, meaningful changes, and checks. Update an existing remote head only if the user authorized it, the checks passed, and another agent has finished work on that branch. If rewriting the remote branch, scope the lease to its previously recorded SHA and explicit head remote. When the lease fails, fetch and reassess.

   ```bash
   git push --force-with-lease="refs/heads/$branch:$old_head" "$head_remote" "HEAD:refs/heads/$branch"
   ```

## Changes by Nick

The adaptation preserves the original branch while rebasing a local copy. It checks for work in other branches and later repository decisions. It ties any authorized PR update to an explicit destination and the head recorded before the rebase.
