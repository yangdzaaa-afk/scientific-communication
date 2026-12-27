"""Run the installed-path CLI from a different working directory, using disposable figure revisions."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scientific-communication" / "scripts" / "review_caption_revision.py"
FIX = ROOT / "tests" / "forward-inputs" / "caption-revision"
BEFORE = "Shaded bar: acquisition interval."
AFTER = "Shaded bar: photometer acquisition from 12 to 19 s."


class CaptionRevisionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.svg = self.dir / "figure.svg"
        self.csv = self.dir / "windows.csv"
        for file in (self.svg, self.csv):
            shutil.copyfile(FIX / file.name, file)
        self.inputs = ["--figure", self.svg.name, "--worksheet", self.csv.name]
        self.original = self.offer()
        self.decide("accept")

    def cli(self, *args, code=0):
        # Even negative tests must leave every supplied artifact/record unchanged.
        files = {p: p.read_bytes() for p in self.dir.iterdir() if p.is_file()}
        run = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.dir, capture_output=True)
        self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        self.assertFalse(run.stderr)
        self.assertEqual(files, {p: p.read_bytes() for p in self.dir.iterdir() if p.is_file()})
        return json.loads(run.stdout)

    def save(self, name, doc):
        (self.dir / name).write_text(json.dumps(doc), encoding="utf-8")

    def offer(self, replacement=AFTER, name="proposal.json"):
        result = self.cli("propose", *self.inputs, "--panel", "panel-Q7", "--caption", "capture-note",
                          "--row", "run-w3", "--field", "start", "--field", "end", "--field", "unit",
                          "--replacement", replacement)
        self.save(name, result)
        return result

    def decide(self, action):
        self.save("decision.json", self.cli("decide", action, "proposal.json"))

    def check(self, op="recheck", code=0, proposal="proposal.json"):
        return self.cli(op, proposal, "decision.json", *self.inputs, code=code)

    def mutate(self, path, old, new):
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new))

    def test_unrelated_changes_reread_current_revisions_without_reapproving(self):
        self.mutate(self.svg, "Indoor photometer timing", "Photometer timing summary")
        self.mutate(self.csv, "reference timer", "timer entry corrected")
        # File names and row order are not identities.
        self.csv.rename(self.dir / "reordered.csv")
        self.csv = self.dir / "reordered.csv"
        head, one, two = self.csv.read_text().splitlines()
        self.csv.write_text("\n".join((head, two, one)) + "\n")
        self.inputs[-1] = self.csv.name
        r = self.check()
        self.assertEqual(r["status"], "fresh_preview")
        self.assertEqual(r["preview"], {"before": BEFORE, "after": AFTER})
        self.assertEqual(r["proposal_id"], self.original["proposal_id"])
        for role, file in (("figure", self.svg), ("worksheet", self.csv)):
            self.assertNotEqual(r["base_sha256"][role], r["checked_sha256"][role])
            self.assertEqual(r["checked_sha256"][role], hashlib.sha256(file.read_bytes()).hexdigest())

    def test_scoped_changes_do_not_inherit_acceptance(self):
        cases = [
            (self.svg, 'id="panel-Q7"', 'id="different-panel"'),  # identical visible panel A and wording
            (self.svg, 'id="bench-timing"', 'id="other-figure"'),
            (self.svg, BEFORE, "Shaded interval excludes start-up."),
            (self.svg, "</svg>", '<g id="panel-Q7"/></svg>'),
            (self.svg, "</svg>", '<text id="capture-note">Duplicate</text></svg>'),
            (self.svg, '<text id="capture-note"', '</g><g id="other"><text id="capture-note"'),
            (self.svg, BEFORE, "<tspan>" + BEFORE + "</tspan>"),  # no flattening
            (self.csv, ",12,19,s,", ",12,16,s,"),
            (self.csv, ",12,19,s,", ",12,19,min,"),
            (self.csv, "bench-windows,run-w3", "another-sheet,run-w3"),
            (self.csv, "run-k9", "run-w3"),
            (self.csv, "run-w3", "run-other"),
            (self.csv, "panel-Q7", "panel-L2"),
            (self.csv, "start,end,unit", "start,end,end"),
        ]
        for file, old, new in cases:
            with self.subTest(new=new):
                shutil.copyfile(FIX / file.name, file)
                self.mutate(file, old, new)
                r = self.check(code=2)
                self.assertEqual(r["status"], "needs_review")
                self.assertTrue(r.get("differences") or r.get("detail"))
                self.assertNotIn("preview", r)
                shutil.copyfile(FIX / file.name, file)

    def test_changed_proposal_or_decision_cannot_carry_disposition(self):
        self.offer("New wording.", "second.json")
        r = self.check(code=2, proposal="second.json")
        self.assertEqual(r["status"], "invalid_input")
        self.assertNotIn("preview", r)
        self.original["proposal"]["replacement"] = "Other edit."
        self.save("proposal.json", self.original)
        self.assertEqual(self.check(code=2)["status"], "invalid_input")
        (self.dir / "decision.json").write_text('{"disposition":"defer","disposition":"accept"}')
        shutil.copyfile(FIX / self.svg.name, self.svg)
        self.offer()
        self.assertEqual(self.check(code=2)["status"], "invalid_input")

    def test_deferred_and_declined_quiet_only_within_checked_scope(self):
        self.mutate(self.svg, "Indoor photometer timing", "Timing")
        for decision, status in (("defer", "quiet_deferred"), ("decline", "quiet_declined")):
            self.decide(decision)
            r = self.check()
            self.assertEqual(r["status"], status)
            self.assertNotIn("preview", r)
            self.assertNotIn("prompt", r)
            self.assertEqual(self.check(op="verify-text", code=2)["status"], "needs_review")
        self.mutate(self.csv, ",12,19,s,", ",10,19,s,")
        self.assertEqual(self.check(code=2)["status"], "needs_review")

    def test_recheck_recognizes_accepted_text_only_under_all_existing_bindings(self):
        self.mutate(self.svg, BEFORE, AFTER)
        report = self.check()
        expected = self.check(op="verify-text")
        self.assertEqual(report, dict(expected, operation="recheck"))
        self.assertNotIn("preview", report)
        self.assertEqual(report["status"], "replacement_text_matches_selected_scope")
        for choice in ("defer", "decline"):
            self.decide(choice)
            self.assertEqual(self.check(code=2)["status"], "needs_review")
        self.decide("accept")
        self.mutate(self.csv, ",12,19,s,", ",12,20,s,")
        report = self.check(code=2)
        self.assertEqual(report["status"], "needs_review")
        self.assertNotIn("readback", report)

    def test_receipt_verifies_only_actual_replacement_on_current_bound_pair(self):
        self.assertEqual(self.check(op="verify-text", code=2)["status"], "needs_review")
        self.mutate(self.svg, BEFORE, AFTER)  # separate, simulated author edit; the CLI only reads
        r = self.check(op="verify-text")
        self.assertEqual(r["status"], "replacement_text_matches_selected_scope")
        self.assertEqual(r["readback"]["target"]["caption_text"], AFTER)
        self.assertEqual(r["readback"]["evidence"]["cells"], {"start": "12", "end": "19", "unit": "s"})
        self.assertEqual(r["checked_sha256"]["figure"], hashlib.sha256(self.svg.read_bytes()).hexdigest())
        self.mutate(self.csv, ",12,19,s,", ",12,23,s,")
        r = self.check(op="verify-text", code=2)
        self.assertEqual(r["status"], "needs_review")
        self.assertEqual(r["differences"][0]["found"]["end"], "23")

    def test_missing_artifact_not_reported_as_checked(self):
        self.csv.rename(self.dir / "unavailable.csv")
        r = self.check(code=2)
        self.assertEqual(r["status"], "needs_review")
        self.assertNotIn("checked_sha256", r)
        self.assertNotIn("preview", r)

    def test_no_default_dependencies_or_author_disposition(self):
        self.assertNotIn("disposition", self.original)
        for fields in (["--field", "start", "--field", "start"], ["--field", "not-a-field"]):
            r = self.cli("propose", *self.inputs, "--panel", "panel-Q7", "--caption", "capture-note",
                         "--row", "run-w3", *fields, "--replacement", AFTER, code=2)
            self.assertEqual(r["status"], "invalid_input")


if __name__ == "__main__":
    unittest.main()
