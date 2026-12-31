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

    def test_argument_references_resolve(self):
        import re
        # Documentation wiring only: exact prose and actual host routing are not tested.
        guides = ("SKILL.md", "references/storyline.md", "references/packet-review.md")
        checked = set()
        for guide in guides:
            path = SKILL.parent / guide
            for target, fragment in re.findall(r"\]\(([^)#]+)#([^)]*)\)", path.read_text()):
                if "://" in target or not fragment:
                    continue
                destination = path.parent / target
                self.assertTrue(destination.is_file(), target)
                headings = re.findall(r"^#+ (.+)$", destination.read_text(), re.M)
                slugs = {re.sub(r"[^\w -]", "", heading.casefold()).replace(" ", "-")
                         for heading in headings}
                self.assertIn(fragment, slugs, f"{guide}: {target}#{fragment}")
                checked.add(fragment)
        self.assertIn("scientific-argument", checked)
        self.assertIn("establish-the-question-gap-and-evidence-chain", checked)

    def test_actual_file_path_is_independent_and_local(self):
        self.assertTrue((SKILL.parent / "references/reviewer-response.md").is_file())
        self.assertTrue((SKILL.parent / "scripts/review_response.py").is_file())
