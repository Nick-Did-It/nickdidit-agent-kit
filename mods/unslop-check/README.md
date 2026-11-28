# Unslop check

By Nick (nickdidit).

Flags certain phrases and punctuation when Claude Code writes or edits Markdown. Run `/unslop-check <draft text>` to check pasted prose. The checks run locally and return matches for you to review.

The numbered checks draw on Lauren Tan and Michael Denyer's pstack port. The [upstream MIT notice](LICENSE.upstream) is included. For a full editing pass, read [unslop in pstack](https://github.com/michael-denyer/pstack-claude/tree/b15f9d8cc5400f12a9cd1d7756894eccff7532f9/plugins/pstack/skills/unslop).

Install in Claude Code:

```text
/plugin install unslop-check --marketplace Nick-Did-It/nickdidit-agent-kit
```
