---
name: reframe
description: Translate plain-English ideas or dictated brain dumps for code, tool, app, or system builds into exact engineering terms, solved patterns, and a sharper build goal. Runs light inline by default, or full with verified links on /reframe.
metadata:
  author: Nick (adapted from Lauren Tan's pstack)
---

# Reframe

Adapted by Nick (nickdidit) from Lauren Tan's `pstack` `reframe` skill (MIT, see [LICENSE](LICENSE)).

Translate plain-English ideas and dictated brain dumps into real engineering language so less gets lost between intent and implementation. Start from the actual repo files, code, and user words, never a vague summary.

## Light inline mode

Default on rough code, tool, app, or system builds and spoken brain dumps. Run this before planning or coding when the user describes a technical build, tool, or behavior in everyday words:

1. Check the relevant repo files or code first if an existing project is involved.
2. If the description could name 2 or 3 different technical problems, list each with its real term and the one sign that separates them. Pick the likeliest one and state why; pause to confirm before coding only if picking the wrong one would build the wrong thing. When an optional detail is missing mid-build, state your default, keep working, and swap in the user's reply when it arrives.
3. Give 3 to 5 real engineering terms and solved patterns that replace the vague phrasing and change what gets built. For each, give a one-sentence plain meaning and the part of the request it names.
4. Name one concrete thing the user did not mention that affects the build.
5. Restate the build goal in precise technical language in 2 to 4 lines so it passes the Clarity Test (two engineers reading it would picture the same thing), then proceed.

Welcome raw, messy spoken dumps without asking the user to trim or polish them first; unstructured detail beats polite one-liners because it carries real constraints.

Skip web link checks for standard, well-known concepts in light mode.

## Full mode (`/reframe`)

Use when the user types `/reframe`, asks to learn the vocabulary, or starts a major unfamiliar build:

1. Start from the repo files, code, and description.
2. Split out 2 or 3 possible problems if the ask is unclear, name the separating sign for each, pick the likeliest one, and state why.
3. Give 5 to 8 terms ranked by how much each changes what gets built. For each term, give its plain one-sentence meaning, the part of the description it names, one real project, paper, or doc that uses it that way with a verified link, and what it lets the user ask an agent for.
4. Pick 2 neighboring fields that solved a similar problem under other names. For each, say what carries over, where the analogy breaks, and which terms come back.
5. Name what the user did not mention that matters.
6. Rewrite the description using the new terms.

In full mode, open every link and confirm it uses the term that way. Cut any citation you cannot confirm.

## When to skip

Skip reframing for simple lookups, status checks, typos, creative-only briefs where engineering jargon adds noise, or prompts that already name exact files, tools, and technical targets.
