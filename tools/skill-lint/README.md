# skill-lint

Validate `SKILL.md` YAML frontmatter, enforce a total prompt-description byte budget, and optionally run an offline routing benchmark.

## Why a byte budget matters

Many agent harnesses inject every installed skill's `name` and `description` into the system prompt and silently drop skills once the combined manifest crosses roughly 20–24 KB. Keeping each description under 280 characters and the combined active catalog under 18,000 bytes prevents silent eviction.

## Run

Check a `skills/` folder:

```bash
python3 tools/skill-lint/skill_lint.py skills
```

Tighten limits or run an offline routing benchmark (`[{"prompt": "...", "skill": "..."}]`):

```bash
python3 tools/skill-lint/skill_lint.py skills --max-desc 280 --max-total-bytes 18000 --benchmark bench.json --min-top2 0.90
```

Run its unit tests:

```bash
python3 -m unittest discover -s tools/skill-lint
```
