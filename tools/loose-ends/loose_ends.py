#!/usr/bin/env python3
"""Find loose ends in a Markdown and agent-skills repo: orphan notes, broken links, and drafts.

Read-only. Scans git-tracked files and prints a Markdown report to stdout.
Usage: python3 tools/loose-ends/loose_ends.py [--skip PREFIX ...] [--link-base DIR]
"""
import argparse
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import date
from urllib.parse import unquote

# Entry points people open directly; nothing needs to link to them.
ENTRY_NAMES = {"README.md", "AGENTS.md", "CLAUDE.md", "SKILL.md", "CREDITS.md", "CHANGELOG.md"}
TEXT_EXT = {
    ".md", ".py", ".js", ".ts", ".tsx", ".json", ".sh", ".html",
    ".yml", ".yaml", ".toml", ".txt", ".css", ".cjs", ".mjs",
}
DEFAULT_SKIP = ("node_modules/", "dist/", "build/")

LINK_RE = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
TODO_RE = re.compile(r"\b(TODO|TBD|FIXME|WIP)\b")
BOX_OPEN_RE = re.compile(r"^\s*[-*] \[ \]", re.M)
BOX_DONE_RE = re.compile(r"^\s*[-*] \[[xX]\]", re.M)
DRAFT_RE = re.compile(r"^(status|state):\s*(draft|wip|todo|pending|in progress)", re.I | re.M)


def repo_root(path=None):
    cmd = ["git", "rev-parse", "--show-toplevel"]
    return subprocess.run(cmd, cwd=path, capture_output=True, text=True, check=True).stdout.strip()


def tracked(skip_prefixes=DEFAULT_SKIP):
    out = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout
    return [p for p in out.splitlines() if not p.startswith(tuple(skip_prefixes)) and os.path.isfile(p)]


def last_change(paths):
    """Date each path was last committed, in one git call."""
    out = subprocess.run(["git", "log", "--name-only", "--format=@%cs"], capture_output=True, text=True, check=True).stdout
    seen, current = {}, None
    wanted = set(paths)
    for line in out.splitlines():
        if line.startswith("@"):
            current = line[1:]
        elif line in wanted and line not in seen:
            seen[line] = current
    return seen


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (UnicodeDecodeError, OSError):
        return ""


def title_of(text, path):
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
        m = re.match(r"name:\s*(.+)", line)
        if m:
            return m.group(1).strip().strip("'\"")
    return os.path.basename(path)


def kind_of(path):
    if path.startswith("reviews/"):
        return "record"
    if path.startswith("skills/"):
        return "skill"
    return "note"


def newer_version(path):
    """If the note sits in a vN folder and a higher vN folder exists beside it, return that name."""
    m = re.search(r"(^|/)(v)(\d+)/", path)
    if not m:
        return None
    parent = path[: m.start(2)]
    n = int(m.group(3))
    try:
        siblings = os.listdir(parent or ".")
    except OSError:
        return None
    higher = sorted(int(x[1:]) for x in siblings if re.fullmatch(r"v\d+", x) and int(x[1:]) > n)
    return f"v{higher[-1]}" if higher else None


_FULL = ""
_REL = None


def _trie_add(trie, key, bucket, value):
    node = trie
    for ch in reversed(key):
        nxt = node.get(ch)
        if nxt is None:
            nxt = {}
            node[ch] = nxt
        node = nxt
    node.setdefault(bucket, []).append(value)


def _trie_add_rel(trie, key, req_dir, value):
    node = trie
    for ch in reversed(key):
        nxt = node.get(ch)
        if nxt is None:
            nxt = {}
            node[ch] = nxt
        node = nxt
    node.setdefault(_REL, {}).setdefault(req_dir, []).append(value)


def find_plain_mentions(notes, texts, inbound):
    """Record plain-text mentions of note paths, relative descendant paths, and entry folders."""
    md_trie = {}
    dir_trie = {}
    other_notes = []
    for note in notes:
        folder = os.path.dirname(note)
        if os.path.basename(note) in ENTRY_NAMES and folder:
            _trie_add(dir_trie, folder, _FULL, note)
        if note.endswith(".md"):
            stem = note[:-3]
            _trie_add(md_trie, stem, _FULL, note)
            idx = stem.find("/")
            while idx != -1:
                _trie_add_rel(md_trie, stem[idx + 1:], stem[:idx], note)
                idx = stem.find("/", idx + 1)
        else:
            other_notes.append(note)

    for src, text in texts.items():
        src_dir = os.path.dirname(src)
        pos = text.find(".md")
        while pos != -1:
            node = md_trie
            if _FULL in node:
                for note in node[_FULL]:
                    if src != note:
                        inbound[note].add(src)
            if src_dir and _REL in node:
                hits = node[_REL].get(src_dir)
                if hits:
                    for note in hits:
                        if src != note:
                            inbound[note].add(src)
            i = pos - 1
            while i >= 0:
                node = node.get(text[i])
                if node is None:
                    break
                if _FULL in node:
                    for note in node[_FULL]:
                        if src != note:
                            inbound[note].add(src)
                if src_dir and _REL in node:
                    hits = node[_REL].get(src_dir)
                    if hits:
                        for note in hits:
                            if src != note:
                                inbound[note].add(src)
                i -= 1
            pos = text.find(".md", pos + 3)

        if dir_trie:
            pos = text.find("/")
            while pos != -1:
                node = dir_trie
                i = pos - 1
                while i >= 0:
                    node = node.get(text[i])
                    if node is None:
                        break
                    if _FULL in node:
                        for note in node[_FULL]:
                            if src != note:
                                inbound[note].add(src)
                    i -= 1
                pos = text.find("/", pos + 1)

    for note in other_notes:
        for src, text in texts.items():
            if src == note or src in inbound[note]:
                continue
            if note in text:
                inbound[note].add(src)
                continue
            rel = os.path.relpath(note, os.path.dirname(src) or ".")
            if not rel.startswith("..") and rel in text:
                inbound[note].add(src)


def scan_repo(root=None, skip_prefixes=DEFAULT_SKIP, link_base="."):
    prev = os.getcwd()
    root_dir = repo_root(root)
    os.chdir(root_dir)
    try:
        files = tracked(skip_prefixes)
        notes = [p for p in files if p.endswith(".md")]
        texts = {
            p: read(p)
            for p in files
            if os.path.splitext(p)[1] in TEXT_EXT and (p.endswith(".md") or os.path.getsize(p) < 300_000)
        }
        dates = last_change(notes)

        inbound = defaultdict(set)
        broken = []
        for src, text in texts.items():
            src_dir = os.path.dirname(src)
            if src.endswith(".md"):
                for target in LINK_RE.findall(text):
                    if re.match(r"^[a-z]+:", target) or target.startswith("#"):
                        continue
                    target = target.strip("<>")
                    if re.match(r"^[a-z0-9-]+:", target):
                        continue
                    clean = unquote(target.split("#")[0].split("?")[0])
                    if not clean or clean.startswith("~") or clean.startswith("/"):
                        continue
                    resolved = os.path.normpath(os.path.join(src_dir, clean))
                    if not os.path.exists(resolved) and os.path.exists(os.path.normpath(clean)):
                        resolved = os.path.normpath(clean)
                    if os.path.exists(resolved):
                        if os.path.isdir(resolved):
                            for name in ("README.md", "SKILL.md"):
                                inbound[os.path.join(resolved, name)].add(src)
                        else:
                            inbound[resolved].add(src)
                    else:
                        broken.append((src, target))

        find_plain_mentions(notes, texts, inbound)

        guides = [t for p, t in texts.items() if p.startswith("skills/") and p.count("/") == 1]
        for note in notes:
            parts = note.split("/")
            if parts[0] != "skills" or len(parts) < 4 or inbound[note]:
                continue
            skill, sub = parts[1], parts[2] + "/"
            own = texts.get(f"skills/{skill}/SKILL.md", "")
            if sub in own or any(skill in g and sub in g for g in guides):
                inbound[note].add(f"skills/{skill} ({sub} folder)")

        rows = []
        for note in notes:
            text = texts.get(note, "")
            base = os.path.basename(note)
            is_entry = base in ENTRY_NAMES
            kind = kind_of(note)
            checklist_like = kind == "skill" or "template" in base.lower()
            open_boxes = 0 if checklist_like else len(BOX_OPEN_RE.findall(text))
            done_boxes = len(BOX_DONE_RE.findall(text))
            todos = 0 if checklist_like else len(TODO_RE.findall(text))
            draft = bool(DRAFT_RE.search(text[:600])) or "draft" in base.lower()
            orphan = not inbound[note] and not is_entry
            superseded = newer_version(note)
            unfinished = open_boxes > 0 or todos > 0 or draft
            if not (orphan or unfinished or superseded):
                continue
            signs = []
            if orphan:
                signs.append("nothing links here")
            if open_boxes:
                signs.append(f"{open_boxes} open checkbox{'es' if open_boxes > 1 else ''}" + (f" ({done_boxes} done)" if done_boxes else ""))
            if todos:
                signs.append(f"{todos} TODO/TBD")
            if draft:
                signs.append("marked draft")
            if superseded:
                signs.append(f"older version ({superseded} exists)")
            rows.append({
                "path": note,
                "title": title_of(text, note),
                "kind": kind,
                "orphan": orphan,
                "signs": signs,
                "date": dates.get(note, "uncommitted"),
                "words": len(text.split()),
            })
        return notes, rows, broken, link_base
    finally:
        os.chdir(prev)


def format_report(notes, rows, broken, link_base="."):
    today = date.today().isoformat()
    records = [r for r in rows if r["kind"] == "record"]
    skill_orphans = [r for r in rows if r["kind"] == "skill" and r["orphan"] and r["path"].count("/") >= 2]
    working = [r for r in rows if r["kind"] != "record" and r not in skill_orphans]
    orphans = [r for r in working if r["orphan"]]

    def link(r):
        title = r["title"].replace("|", "/")
        rel = os.path.relpath(r["path"], link_base) if link_base else r["path"]
        return f"[{title}]({rel})<br>`{r['path']}`"

    out = [
        f"# Loose ends report, {today}\n",
        "Read-only report. Each row is a note that may need a link, a finish, or a delete. Nothing was changed.\n",
        f"**Totals.** {len(notes)} notes scanned. {len(orphans)} working notes have nothing pointing to them. "
        f"{len(working) - len(orphans)} more are linked but look unfinished or replaced. "
        f"{len(skill_orphans)} skill reference files are unreachable (no file or folder pointer). "
        f"{len(records)} review records are unlinked. "
        f"{len(broken)} {'link points' if len(broken) == 1 else 'links point'} to a missing file.\n",
        "**What the signs mean.**\n",
        "- *nothing links here*: no other file links to this note or names its path.",
        "- *open checkboxes* or *TODO/TBD*: work written down and not checked off. Skills and templates are skipped.",
        "- *marked draft*: the filename or a `status:` header says draft.",
        "- *older version*: the note sits in a `vN` folder and a newer `vN` folder exists beside it.\n",
    ]

    def folder_of(path):
        parts = path.split("/")
        return "/".join(parts[:2]) if parts[0] == "projects" and len(parts) > 2 else (parts[0] if len(parts) > 1 else ".")

    folders = defaultdict(list)
    for r in working:
        folders[folder_of(r["path"])].append(r)

    if folders:
        out.append("## Working notes\n")
        for folder in sorted(folders):
            group = sorted(folders[folder], key=lambda r: (r["path"].count("/"), r["path"]))
            out.append(f"### `{folder}/`\n")
            out.append("| Note | Signs | Last changed | Words |")
            out.append("|---|---|---|---:|")
            for r in group:
                out.append(f"| {link(r)} | {'; '.join(r['signs'])} | {r['date']} | {r['words']} |")
            out.append("")

    if skill_orphans:
        out.append("## Skill files their skill never mentions\n")
        out.append("Each skill below has reference files that its `SKILL.md` never names. Agents only read files a skill points to.\n")
        by_skill = defaultdict(list)
        for r in skill_orphans:
            by_skill[r["path"].split("/")[1]].append(r["path"].split("/", 2)[2])
        out.append("| Skill | Files never mentioned |")
        out.append("|---|---|")
        for skill in sorted(by_skill):
            target = os.path.relpath(f"skills/{skill}/SKILL.md", link_base) if link_base else f"skills/{skill}/SKILL.md"
            out.append(f"| [{skill}]({target}) | {', '.join('`' + f + '`' for f in sorted(by_skill[skill]))} |")
        out.append("")

    if records:
        out.append("## Review records\n")
        out.append("| Note | Last changed |")
        out.append("|---|---|")
        for r in sorted(records, key=lambda r: r["path"]):
            out.append(f"| {link(r)} | {r['date']} |")
        out.append("")

    out.append("## Broken links\n")
    if not broken:
        out.append("None found.\n")
    else:
        out.append("| In note | Points to |")
        out.append("|---|---|")
        for src, target in sorted(broken):
            out.append(f"| `{src}` | `{target}` |")
        out.append("")

    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only Markdown and skill hygiene scanner.")
    parser.add_argument("--root", default=None, help="Path inside the Git repository to scan (default: current repo).")
    parser.add_argument("--skip", action="append", default=[], help="Extra path prefix to skip (repeatable).")
    parser.add_argument("--link-base", default=".", help="Directory relative links in the report resolve from (default: repo root).")
    args = parser.parse_args(argv)
    skip = list(DEFAULT_SKIP) + args.skip
    notes, rows, broken, link_base = scan_repo(root=args.root, skip_prefixes=skip, link_base=args.link_base)
    print(format_report(notes, rows, broken, link_base=link_base))
    return 0


if __name__ == "__main__":
    sys.exit(main())
