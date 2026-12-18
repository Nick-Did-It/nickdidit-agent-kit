# riff

Claude Code plugin that runs three parallel creative pitches on a brief and displays them side by side before anything gets built.

## What it does

- Adds `/riff <brief text or file path>` and the `riff` model tool.
- Calls three parallel lenses on `sonnet`:
  - **Safe bet:** clear, commercially reliable direction.
  - **Bold swing:** unexpected, high-contrast direction with a real creative risk.
  - **Heart:** story-first direction anchored in one human or character moment.
- Opens a three-column side-by-side pane (`Riff: three directions`) so you can pick one or combine beats before spending build time.
- Nudges the model to offer `riff` when a prompt asks for ideas, concepts, angles, or treatments.

## Install

```text
/plugin install riff --marketplace Nick-Did-It/nickdidit-agent-kit
```
