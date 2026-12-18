# loose-ends

Read-only Markdown and agent-skills hygiene scanner. Uses only Git and the Python 3 standard library.

## What it catches

- **Orphan notes:** tracked `.md` files that no other file links to or mentions by path.
- **Unfinished notes:** open `- [ ]` checkboxes, `TODO`/`TBD`/`FIXME`/`WIP` markers, or `status: draft` headers (skipping `skills/` and template files where checkboxes are instructions).
- **Superseded versions:** notes inside a `vN/` folder when a higher `vN/` sibling exists.
- **Invisible skill references:** files under `skills/<skill>/references/` that `SKILL.md` never points to.
- **Broken relative links:** Markdown links pointing to files that do not exist.

## Run

From any Git repo root:

```bash
python3 tools/loose-ends/loose_ends.py
```

Save to a subfolder (adjusting relative links in the report):

```bash
python3 tools/loose-ends/loose_ends.py --link-base reviews > reviews/$(date +%F)-loose-ends.md
```

Run its unit tests:

```bash
python3 -m unittest discover -s tools/loose-ends
```
