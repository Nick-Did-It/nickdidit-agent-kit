---
name: sharpen
description: Make a major task, spec, or review deeper rather than bigger, then rewrite the brief around raw evidence, concrete tools, and an external check.
disable-model-invocation: true
metadata:
  author: Nick (adapted from Lauren Tan's pstack)
---

# Sharpen

Adapted by Nick (nickdidit) from Lauren Tan's `pstack` `sharpen` skill (MIT, see [LICENSE](LICENSE)).

Make a major task, spec, or plan review deeper, not bigger. Skip on small tasks and routine fixes.

## Four questions before rewriting

Answer all four plainly from the real project and files:

1. Name what a top expert in this field would do here that the current brief does not ask for.
2. Name the rawest starting material they would inspect instead of digested summaries.
3. Name the specific methods and tools they would use.
4. Name what check outside the builder and requester proves the result is right.

## Rewrite the brief

Rewrite the prompt or spec to ask for those four items directly.

Instruct the builder to prototype any technical choice an experiment can settle and recommend the winner from observed results. Leave product, taste, and spending choices for the user.

## Use in reviews

In plan reviews and non-blocking outside-perspective passes, run the four questions above to catch shallow assumptions, missing raw evidence, or weak verification. Blocking PR reviews should stay on real defects and never block a routine diff with new scope from `sharpen`.
