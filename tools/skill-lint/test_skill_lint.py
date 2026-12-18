"""Unit tests for skill_lint.py."""
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import skill_lint as sl  # noqa: E402


class SkillLintTest(unittest.TestCase):
    def make_skill(self, root, folder, content):
        d = pathlib.Path(root) / folder
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(content, encoding="utf-8")

    def test_valid_skills_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make_skill(tmp, "alpha", "---\nname: alpha\ndescription: Run alpha checks.\n---\n# Alpha\n")
            self.make_skill(tmp, "beta", "---\nname: beta\ndescription: Build beta assets.\n---\n# Beta\n")
            summary, errors = sl.lint_skills(tmp)
            self.assertEqual(errors, [])
            self.assertEqual(summary["count"], 2)

    def test_folder_mismatch_and_long_desc_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make_skill(tmp, "alpha", f"---\nname: wrong\ndescription: {'x' * 300}\n---\n")
            _, errors = sl.lint_skills(tmp, max_desc=280)
            self.assertEqual(len(errors), 2)

    def test_total_byte_budget_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make_skill(tmp, "alpha", "---\nname: alpha\ndescription: Short description here.\n---\n")
            _, errors = sl.lint_skills(tmp, max_total_bytes=10)
            self.assertTrue(any("total active skill metadata" in e for e in errors))

    def test_routing_benchmark(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make_skill(tmp, "catch-up", "---\nname: catch-up\ndescription: Triage a stale branch or PR against origin.\n---\n")
            self.make_skill(tmp, "reframe", "---\nname: reframe\ndescription: Translate plain-English brain dumps into engineering terms.\n---\n")
            bench = pathlib.Path(tmp) / "bench.json"
            bench.write_text(json.dumps([
                {"prompt": "catch up on this stale PR branch", "skill": "catch-up"},
                {"prompt": "reframe my plain-English dump into engineering terms", "skill": "reframe"},
            ]), encoding="utf-8")
            summary, errors = sl.lint_skills(tmp, benchmark_path=bench, min_top2=1.0)
            self.assertEqual(errors, [])
            self.assertEqual(summary["benchmark"]["hits"], 2)

    def test_fallback_parser_catches_long_block_scalar(self):
        with tempfile.TemporaryDirectory() as tmp:
            long_body = "  " + ("word " * 70).strip()
            self.make_skill(tmp, "folded", f"---\nname: folded\ndescription: >-\n{long_body}\n---\n# Folded\n")
            colon_body = "  see https://example.com and " + ("word " * 70).strip()
            self.make_skill(tmp, "wrapped", f"---\nname: wrapped\ndescription: Start\n{colon_body}\n---\n# Wrapped\n")
            orig = sl._pyyaml
            sl._pyyaml = None
            try:
                _, errors = sl.lint_skills(tmp, max_desc=280)
            finally:
                sl._pyyaml = orig
            self.assertEqual(len([e for e in errors if "limit 280" in e]), 2)

    def test_repo_skills_pass_budget(self):
        repo_skills = pathlib.Path(__file__).resolve().parents[2] / "skills"
        summary, errors = sl.lint_skills(repo_skills)
        self.assertEqual(errors, [])
        self.assertGreaterEqual(summary["count"], 1)


if __name__ == "__main__":
    unittest.main()
