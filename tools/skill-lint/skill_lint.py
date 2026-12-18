#!/usr/bin/env python3
"""Validate SKILL.md YAML headers, description prompt budgets, and optional routing accuracy.

Works with Python 3 standard library alone; uses PyYAML automatically when installed.
Usage:
  python3 tools/skill-lint/skill_lint.py [skills_dir]
  python3 tools/skill-lint/skill_lint.py skills --max-desc 280 --max-total-bytes 18000
  python3 tools/skill-lint/skill_lint.py skills --benchmark benchmark.json --min-top2 0.90
"""
import argparse
import json
import pathlib
import re
import sys

try:
    import yaml as _pyyaml
except ImportError:
    _pyyaml = None

HEADER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)
TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "a", "an", "and", "any", "are", "as", "at", "be", "by", "do", "for", "from", "get", "he",
    "her", "his", "how", "i", "if", "in", "into", "is", "it", "its", "me", "my", "new", "not",
    "of", "on", "one", "or", "out", "so", "that", "the", "their", "them", "this", "to", "up",
    "use", "when", "with", "you", "your",
}


def parse_frontmatter(raw):
    """Parse YAML frontmatter using PyYAML if available, else a stdlib parser with block-scalar support."""
    if _pyyaml is not None:
        return _pyyaml.safe_load(raw)
    return _parse_frontmatter_fallback(raw)


def _parse_frontmatter_fallback(raw):
    data = {}
    lines = raw.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        if line[0] in (" ", "\t"):
            i += 1
            continue
        if ":" not in line:
            raise ValueError(f"invalid frontmatter line: {line!r}")
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if val in (">", ">-", ">+", "|", "|-", "|+"):
            style = val[0]
            block = []
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    block.append("")
                    i += 1
                elif nxt[0] in (" ", "\t"):
                    block.append(nxt.strip())
                    i += 1
                else:
                    break
            data[key] = (" ".join(b for b in block if b) if style == ">" else "\n".join(block)).strip()
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1].replace("''", "'") if val[0] == "'" else val[1:-1]
            i += 1
        else:
            parts = [val] if val else []
            i += 1
            while i < len(lines) and lines[i] and lines[i][0] in (" ", "\t") and ":" not in lines[i].lstrip():
                parts.append(lines[i].strip())
                i += 1
            val = " ".join(parts).strip()
        data[key] = val
    return data


def load_skill(skill_md):
    """Return (data_dict, errors_list) for one SKILL.md path."""
    errors = []
    text = skill_md.read_text(encoding="utf-8")
    m = HEADER_RE.match(text)
    if not m:
        return None, [f"{skill_md}: missing YAML frontmatter (--- ... ---)"]
    try:
        data = parse_frontmatter(m.group(1))
    except Exception as exc:
        return None, [f"{skill_md}: invalid YAML frontmatter ({exc})"]
    if not isinstance(data, dict):
        return None, [f"{skill_md}: frontmatter must be a mapping"]
    name = data.get("name")
    desc = data.get("description")
    if not isinstance(name, str) or not name.strip():
        errors.append(f"{skill_md}: missing non-empty 'name'")
    if not isinstance(desc, str) or not desc.strip():
        errors.append(f"{skill_md}: missing non-empty 'description'")
    if isinstance(name, str) and name.strip() and name.strip() != skill_md.parent.name:
        errors.append(f"{skill_md}: frontmatter name {name!r} does not match folder {skill_md.parent.name!r}")
    return data, errors


def tokenize(text):
    return {t for t in TOKEN_RE.findall(text.lower()) if len(t) > 1 and t not in STOPWORDS}


def rank_skills(prompt, skills):
    """Simple offline lexical top-k scorer for routing benchmarks."""
    p_toks = tokenize(prompt)
    scored = []
    for name, desc in skills.items():
        name_toks = tokenize(name.replace("-", " "))
        desc_toks = tokenize(desc)
        score = 2.0 * len(p_toks & name_toks) + len(p_toks & desc_toks)
        scored.append((score, name))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [name for _, name in scored]


def lint_skills(skills_dir, max_desc=280, max_total_bytes=18_000, benchmark_path=None, min_top2=0.90):
    """Validate every */SKILL.md under skills_dir. Returns (summary_dict, errors_list)."""
    root = pathlib.Path(skills_dir)
    if not root.is_dir():
        return {"count": 0, "total_bytes": 0}, [f"{root}: directory not found"]

    skill_files = sorted(root.glob("*/SKILL.md"))
    errors = []
    skills = {}
    total_bytes = 0

    for smd in skill_files:
        data, file_errors = load_skill(smd)
        errors.extend(file_errors)
        if not data:
            continue
        name = str(data.get("name", "")).strip()
        desc = str(data.get("description", "")).strip()
        if not name or not desc:
            continue
        if len(desc) > max_desc:
            errors.append(f"{smd}: description is {len(desc)} chars (limit {max_desc})")
        total_bytes += len(f"{name}: {desc}".encode("utf-8"))
        skills[name] = desc

    if total_bytes > max_total_bytes:
        errors.append(
            f"{root}: total active skill metadata is {total_bytes} bytes (limit {max_total_bytes}; "
            "oversized manifests can cause agent harnesses to evict skills silently)"
        )

    bench_summary = None
    if benchmark_path:
        cases = json.loads(pathlib.Path(benchmark_path).read_text(encoding="utf-8"))
        hits = 0
        misses = []
        for entry in cases:
            prompt, expected = entry["prompt"], entry["skill"]
            top2 = rank_skills(prompt, skills)[:2]
            if expected in top2:
                hits += 1
            else:
                misses.append((prompt, expected, top2))
        rate = hits / len(cases) if cases else 1.0
        bench_summary = {"hits": hits, "total": len(cases), "rate": rate}
        if rate < min_top2:
            errors.append(f"routing benchmark top-2 rate {rate:.1%} is below {min_top2:.1%}")
            for prompt, expected, top2 in misses[:5]:
                errors.append(f"  miss: {prompt!r} -> expected {expected!r}, got {top2}")

    return {"count": len(skill_files), "total_bytes": total_bytes, "benchmark": bench_summary}, errors


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate SKILL.md headers and prompt-budget limits.")
    parser.add_argument("skills_dir", nargs="?", default="skills", help="Directory containing <skill>/SKILL.md folders.")
    parser.add_argument("--max-desc", type=int, default=280, help="Maximum description length in characters (default: 280).")
    parser.add_argument("--max-total-bytes", type=int, default=18_000, help="Maximum combined skill metadata bytes (default: 18000).")
    parser.add_argument("--benchmark", default=None, help="Optional JSON list of {prompt, skill} objects for offline top-2 routing checks.")
    parser.add_argument("--min-top2", type=float, default=0.90, help="Minimum top-2 routing match rate (default: 0.90).")
    args = parser.parse_args(argv)

    summary, errors = lint_skills(
        args.skills_dir,
        max_desc=args.max_desc,
        max_total_bytes=args.max_total_bytes,
        benchmark_path=args.benchmark,
        min_top2=args.min_top2,
    )
    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1
    bench = ""
    if summary["benchmark"]:
        b = summary["benchmark"]
        bench = f", benchmark {b['hits']}/{b['total']} ({b['rate']:.0%})"
    print(f"OK: {summary['count']} skill(s), {summary['total_bytes']}/{args.max_total_bytes} bytes{bench}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
