"""Metadata discoverability guard, not a claim about client model routing."""
from pathlib import Path
import unittest

SKILL = Path(__file__).resolve().parents[1] / "scientific-communication" / "SKILL.md"


class EntryBoundaryTests(unittest.TestCase):
    def test_reviewer_evidence_is_discoverable_in_frontmatter(self):
        _, meta, body = SKILL.read_text(encoding="utf-8").split("---", 2)
        description = next(line.removeprefix("description: ") for line in meta.splitlines()
                           if line.startswith("description: "))
        self.assertLessEqual(len(description), 1024)
        for phrase in ("reviewer responses", "Results/manuscript/SI", "审稿回复", "证据核对",
                       "Not a plotting", "document-formatting", "raw-data processing"):
            self.assertIn(phrase, description)
        self.assertIn("small inline case", body)
        self.assertIn("no file creation or tool is needed", body)
        self.assertIn("unless the source establishes it", body)

    def test_argument_discoverability_and_local_scope(self):
        _, meta, body = SKILL.read_text(encoding="utf-8").split("---", 2)
        description = next(line.removeprefix("description: ") for line in meta.splitlines()
                           if line.startswith("description: "))
        for phrase in ("competing mechanisms", "novelty", "mock peer review",
                       "这个现象怎么解释", "这个机理站得住吗", "缺什么对照", "Discussion怎么写"):
            self.assertIn(phrase, description)
        self.assertIn("A request for language-only revision remains local", body)
        self.assertIn("references/writing-and-evidence.md#scientific-argument", body)
        self.assertIn("## Scientific argument", (SKILL.parent / "references/writing-and-evidence.md").read_text())
        self.assertIn("## Establish the question, gap and evidence chain",
                      (SKILL.parent / "references/storyline.md").read_text())

    def test_actual_file_path_is_independent_and_local(self):
        self.assertTrue((SKILL.parent / "references/reviewer-response.md").is_file())
        self.assertTrue((SKILL.parent / "scripts/review_response.py").is_file())
