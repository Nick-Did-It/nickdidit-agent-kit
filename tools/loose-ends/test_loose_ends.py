"""Equivalence tests for loose_ends.py plain-text mention indexing."""
import os
import sys
import unittest
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import loose_ends as le  # noqa: E402


def naive_plain_mentions(notes, texts, inbound):
    """Reference O(notes x texts) implementation."""
    for note in notes:
        folder = os.path.dirname(note)
        needles = {note}
        if os.path.basename(note) in le.ENTRY_NAMES and folder:
            needles.add(folder + "/")
        for src, text in texts.items():
            if src == note or src in inbound[note]:
                continue
            if any(n in text for n in needles):
                inbound[note].add(src)
                continue
            rel = os.path.relpath(note, os.path.dirname(src) or ".")
            if not rel.startswith("..") and rel in text:
                inbound[note].add(src)


class LooseEndsPlainMentionsTest(unittest.TestCase):
    def assertMatchesNaive(self, notes, texts):
        expected = defaultdict(set)
        actual = defaultdict(set)
        naive_plain_mentions(notes, texts, expected)
        le.find_plain_mentions(notes, texts, actual)
        self.assertEqual(
            {k: v for k, v in actual.items() if v},
            {k: v for k, v in expected.items() if v},
        )

    def test_synthetic_edge_cases_match_naive(self):
        notes = [
            "README.md",
            "notes.md",
            "skills/demo/SKILL.md",
            "skills/demo/README.md",
            "skills/demo/references/guide.md",
            "skills/demo/references/sub/deep.md",
            "skills/other/guide.md",
            "projects/alpha/Case.md",
            "a/b/x.md",
            "b/x.md",
            "x.md",
        ]
        texts = {
            "README.md": "Read README.md and my-notes.md and skills/demo/ plus a/b/x.md.",
            "notes.md": "Self mention notes.md should not link to itself; see projects/alpha/case.md (wrong case).",
            "skills/demo/SKILL.md": "Open references/guide.md and references/sub/deep.md and SKILL.md.",
            "skills/demo/references/index.py": "uses guide.md and sub/deep.md, not skills/other/guide.md",
            "skills/other/main.py": "mentions guide.md (only matches skills/other/guide.md) and x.md",
            "projects/alpha/run.sh": "calls Case.md and mentions b/x.md",
            "a/runner.py": "mentions b/x.md (matches a/b/x.md via relpath and b/x.md via full path)",
            "unrelated/file.txt": "plain text mentioning skills/demo/ and nothing else",
        }
        self.assertMatchesNaive(notes, texts)

    def test_preexisting_inbound_preserved(self):
        notes = ["a/note.md"]
        texts = {"a/other.md": "see note.md"}
        inbound = defaultdict(set, {"a/note.md": {"preexisting.md"}})
        le.find_plain_mentions(notes, texts, inbound)
        self.assertEqual(inbound["a/note.md"], {"preexisting.md", "a/other.md"})

    def test_non_md_fallback_matches_naive(self):
        notes = ["a/spec.txt", "a/README.md"]
        texts = {"a/caller.py": "reads spec.txt and a/", "b/other.py": "reads a/spec.txt"}
        self.assertMatchesNaive(notes, texts)

    def test_scan_skips_deleted_and_dangling_tracked_files(self):
        import subprocess
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            (root / "gone.json").write_text("{}\n", encoding="utf-8")
            os.symlink("missing-target.json", root / "dead.json")
            subprocess.run(["git", "add", "README.md", "gone.json", "dead.json"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=root, check=True)
            (root / "gone.json").unlink()
            notes, rows, broken, _ = le.scan_repo(root=str(root))
            self.assertEqual(notes, ["README.md"])
            self.assertEqual(rows, [])
            self.assertEqual(broken, [])


if __name__ == "__main__":
    unittest.main()
