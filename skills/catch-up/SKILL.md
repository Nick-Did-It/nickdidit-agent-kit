---
name: catch-up
description: "Get back into flow on a stale branch or PR, or drop obsolete work: verify against origin, clean up task-started processes safely, or modernize locally and give a 15-second ELI5."
metadata:
  author: Nick (adapted from Theo Browne's tstack)
---

# Catch Up

Adapted by Nick (nickdidit) from Theo Browne's tstack `catch-up` (MIT, see [LICENSE](LICENSE)).

Get back into flow on a stale branch, pull request, or agent thread with low cognitive load, or clear it out when the work is no longer needed.

## Permissions

A "catch up" request authorizes:

- fetching `origin` and checking live PR, issue, CI, and review state;
- stopping task-started local processes strictly by recorded handle or verified PID;
- rebasing onto a new local branch in your own worktree against the actual base branch and running focused local checks on **CONTINUE**.

Closing an open PR or issue, posting a public comment, and force-pushing a remote PR branch each require separate, explicit authorization from the user in the conversation. Never merge or close someone else's PR, and never push directly to `main`.

## 1. Check if the work is still needed

Fetch latest `origin` and check live remote state and the PR's actual base branch (or `origin/<default-branch>` when there is no PR). If network or forge access is unavailable, report what could not be checked instead of guessing.

Verify:

- Was this branch's PR (or every spawned PR) already merged or closed?
- Does the problem still exist on the base branch (not fixed, removed, or superseded by newer code or decisions)?
- Is another branch, PR, or collaborator already further along?
- Is the remaining work still worth attention?

Choose **DROP** only when the evidence is clear. Choose **CONTINUE** when the work is still needed or dropping is a borderline call.

## 2A. DROP: clean up and close out

1. **Open remote PRs or issues:**
   - If the PR or issue is already merged or closed, or none was opened, move to step 2.
   - If an open PR or obsolete issue exists and the user explicitly authorized closing in this conversation, close it with a one-line reason (leave a shared issue open if closing in favor of a collaborator's open PR).
   - If closing in favor of another PR warrants a handoff comment, post it only if the user separately authorized posting that comment; otherwise draft the comment text for approval.
   - Without closing authorization, do not close or comment yet; recommend the exact one-line close action for the user's approval.
2. **Clean up local resources:** Stop processes and resources created by this task and recorded in the session (dev servers, watchers, tunnels, preview processes, temp databases or branches) strictly by recorded handle or verified PID command line. Never kill or delete by port, process name, pattern, or guess. Leave shared data, active background renders, and user-owned dirty worktree files untouched and note them.
3. **Host thread cleanup (optional):** If your agent host supports settling or archiving finished threads and nothing waits on the user (no unread final report, no unpushed work worth keeping, no dirty user files, no unapproved open PR/issue), settle the thread and post a short receipt. On any blocker or pending decision, leave it open.

## 2B. CONTINUE: modernize and ELI5

1. **Modernize (local-first):**
   - Check changes on the actual base branch since divergence for conceptual conflicts (changed APIs, invariants, rules, or deleted/moved paths). A clean rebase does not prove the implementation still fits.
   - If the goal still holds but the implementation no longer fits, stop before rebasing or pushing and note the smallest credible rewrite in the ELI5.
   - Otherwise follow [modernize](../modernize/SKILL.md): record the PR base branch, head repository, head branch, and remote head SHA (if any); rebase onto a new local branch at the recorded head in your own worktree so the original branch keeps its commits (leaving dirty user edits untouched); verify intent with `git range-diff`; and run focused checks for the touched area.
   - Update the remote PR branch only when the user explicitly authorizes that push, checks pass, no other worktree has the branch checked out (`git worktree list`), and no active session is still working on it. Push explicitly with the pre-rebase remote head SHA lease:
     `git push --force-with-lease=refs/heads/<branch>:<recorded-remote-sha> <head-remote> HEAD:refs/heads/<branch>`.
   - On multi-PR threads, summarize the live status of each spawned PR against its base branch rather than rebasing every child automatically.
2. **ELI5 (15-second scan):** Skip commit logs and diff play-by-play. Reply in four short blocks:
   - **What this is:** one sentence on the problem and why it still matters.
   - **Where it's at:** PR or issue link (if any), branch, what is built, rebase or rework status, and live CI/review state.
   - **What's left:** 1 to 3 bullets on actual blockers or remaining work.
   - **Next step:** one concrete action or single decision, recommendation first.
