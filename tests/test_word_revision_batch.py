"""CLI-only multi-decision acceptance on invented encoder timing notes and a real DOCX package."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_word_bookmark_revision import package, run_text, simple, SCRIPT


DOCID = "296B4031"
ROWS = {
    "ZeroBand": ("Zero band width.", "The zero band spans 8 marks."),
    "RingSweep": ("Ring sweep width.", "The ring sweep spans 15 marks."),
    "IndexStop": ("Index stop note.", "The index stopped at the guide."),
    "PriorPass": ("Earlier pass note.", "The earlier pass is shown separately."),
    "PanelFace": ("Panel face note.", "The panel face is shown edge-on."),
}
CSV = ("worksheet_id,measurement_id,document_id,bookmark,span_marks\n"
       f"encoder-sheet,z,{DOCID},ZeroBand,8\nencoder-sheet,r,{DOCID},RingSweep,15\n")


def manuscript(path, *, copy="Timing sheet.", applied=(), duplicate=None, docid=DOCID):
    body = simple(copy)
    for i, (bookmark, phrases) in enumerate(ROWS.items(), 1):
        def para(pid, mark):
            return (f'<w:p w14:paraId="{pid:08X}"><w:bookmarkStart w:id="{mark}" w:name="{bookmark}"/>'
                    + run_text(phrases[bookmark in applied]) + f'<w:bookmarkEnd w:id="{mark}"/></w:p>')
        body += para(0x3C00000 + i, i)
        if duplicate == bookmark:
            body += para(0x1B00000 + i, i + 9)
    package(path, body=body, docid=docid)


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.doc = self.d / "index.docx"
        self.sheet = self.d / "spans.csv"
        manuscript(self.doc)
        self.sheet.write_text(CSV)

    def cli(self, *args, code=0):
        def hashes():
            return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.d.iterdir()}
        snapshot = hashes()
        r = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], cwd=self.d, capture_output=True)
        self.assertEqual(snapshot, hashes())
        self.assertEqual(code, r.returncode, (r.stdout, r.stderr))
        self.assertFalse(r.stderr)
        return json.loads(r.stdout)

    def save(self, name, doc):
        (self.d / name).write_text(json.dumps(doc))
        return name

    def offer(self, label, name, choice="accept", row=None, wording=None):
        dep = ["--worksheet", self.sheet.name, "--row", row, "--field", "span_marks"] if row else []
        prop = self.save(label+".proposal", self.cli("propose", "--manuscript", self.doc.name,
                         "--bookmark", name, "--replacement", wording or ROWS[name][1], *dep))
        dec = self.save(label+".decision", self.cli("decide", choice, prop))
        return prop, dec

    def batch(self, *pairs, sheet=True, code=0):
        args = [v for op, pair in pairs for v in ("--"+op, *pair)]
        return self.cli("batch", "--manuscript", self.doc.name,
                        *(["--worksheet", self.sheet.name] if sheet else []), *args, code=code)

    def test_mixed_verdicts_match_individual_checks_with_no_scope_promotion(self):
        fresh = self.offer("a", "ZeroBand", row="z")
        stale = self.offer("b", "RingSweep", row="r")
        quiet = self.offer("c", "IndexStop", "defer")
        declined = self.offer("d", "PanelFace", "decline")
        verified = self.offer("e", "PriorPass")
        self.sheet.write_text(CSV.replace(",15\n", ",17\n"))
        manuscript(self.doc, copy="Timing notes revised.", applied=["PriorPass"])
        pairs = [("recheck", fresh), ("verify-text", verified), ("recheck", quiet),
                 ("recheck", stale), ("recheck", declined), ("recheck", (fresh[0], stale[1]))]
        batch = self.batch(*pairs, code=2)
        statuses = ["fresh_preview", "replacement_text_matches_selected_scope", "quiet_deferred",
                    "needs_review", "quiet_declined", "invalid_input"]
        self.assertEqual(batch["status"], "items_need_attention")
        self.assertEqual(batch["attention_items"], [4, 6])
        self.assertEqual(batch["counts"], {k:1 for k in statuses})
        for i, (entry, (op, pair), status) in enumerate(zip(batch["items"], pairs, statuses), 1):
            r = entry["result"]
            self.assertEqual((entry["item"], r["operation"], r["status"]), (i, op, status))
            self.assertEqual((entry["proposal_file"], entry["decision_file"]), pair)
            self.assertEqual("preview" in r, status == "fresh_preview")
            if status != "invalid_input":
                args = ["--worksheet", self.sheet.name] if pair in [fresh, stale] else []
                solo = self.cli(op, *pair, "--manuscript", self.doc.name, *args,
                                code=2 if status=="needs_review" else 0)
                self.assertEqual(r, solo)

    def test_missing_or_unbound_worksheet_only_blocks_its_dependents(self):
        backed = self.offer("a", "ZeroBand", row="z")
        text = self.offer("c", "IndexStop")
        for sheet in (False, True):
            if sheet:
                self.sheet.rename(self.d / "gone.csv")
            r = self.batch(("recheck", backed), ("recheck", text), sheet=sheet, code=2)
            a, b = (x["result"] for x in r["items"])
            self.assertEqual((a["status"], b["status"]), ("needs_review", "fresh_preview"))
            self.assertNotIn("checked_sha256", a)
            self.assertEqual(set(b["checked_sha256"]), {"manuscript"})

    def test_no_reuse_across_invocations_even_after_equal_length_equal_mtime_edit(self):
        backed = self.offer("a", "ZeroBand", row="z")
        text = self.offer("c", "IndexStop", "defer")
        args = [("recheck", backed), ("recheck", text)]
        r1 = self.batch(*args)
        stamp = self.sheet.stat()
        self.sheet.write_text(CSV.replace(",8\n", ",9\n"))
        os.utime(self.sheet, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.assertEqual(self.sheet.stat().st_size, stamp.st_size)
        r2 = self.batch(*args, code=2)
        self.assertEqual(r1["counts"], {"fresh_preview":1, "quiet_deferred":1})
        self.assertEqual(r2["counts"], {"needs_review":1, "quiet_deferred":1})
        self.assertNotEqual(r1["items"][0]["result"]["checked_sha256"]["worksheet"],
                            r2["items"][0]["result"]["checked_sha256"]["worksheet"])

    def test_unknown_edit_history_reports_only_work_left_and_holds_competing_acceptances(self):
        backed = self.offer("with-source", "ZeroBand", row="z")
        weak = self.offer("text-only", "ZeroBand")
        other = self.offer("other", "IndexStop")
        manuscript(self.doc, applied=["ZeroBand"])
        r = self.batch(("recheck", backed), ("recheck", other))
        self.assertEqual(r["counts"], {"replacement_text_matches_selected_scope":1, "fresh_preview":1})
        self.assertEqual(r["attention_items"], [])
        self.assertNotIn("preview", r["items"][0]["result"])
        self.sheet.write_text(CSV.replace(",8\n", ",9\n"))
        r = self.batch(("recheck", weak), ("recheck", backed), ("recheck", other), code=2)
        a, b, c = [row["result"] for row in r["items"]]
        self.assertEqual(r["attention_items"], [1,2])
        self.assertEqual(a["batch_conflicts"][0]["code"], "competing_accepted_proposals")
        self.assertNotIn("readback", a)
        self.assertIn("differences", b)
        self.assertEqual(c["status"], "fresh_preview")

    def test_competing_proposals_do_not_override_stale_source_with_text_only_approval(self):
        strong = self.offer("with-source", "ZeroBand", row="z")
        weak = self.offer("text-only", "ZeroBand")  # same exact wording but different decision scope
        other = self.offer("other", "IndexStop")
        self.sheet.write_text(CSV.replace(",8\n", ",9\n"))
        r = self.batch(("recheck", weak), ("recheck", strong), ("recheck", other), code=2)
        weak, strong, other = [x["result"] for x in r["items"]]
        self.assertNotIn("preview", weak)
        self.assertEqual(weak["batch_conflicts"], [{"code":"competing_accepted_proposals","items":[1,2]}])
        self.assertIn("differences", strong)
        self.assertEqual(other["status"], "fresh_preview")

    def test_inconsistent_decisions_not_resolved_by_order_or_quiet_choice(self):
        accepted = self.offer("a", "IndexStop")
        later = self.save("b.decision", self.cli("decide", "defer", accepted[0]))
        r = self.batch(("recheck", (accepted[0], later)), ("recheck", accepted), sheet=False, code=2)
        for x in r["items"]:
            out = x["result"]
            self.assertEqual(out["status"], "needs_review")
            self.assertEqual(out["batch_conflicts"], [{"code":"conflicting_dispositions","items":[1,2]}])
            self.assertNotIn("preview", out)

    def test_duplicate_binding_and_wrong_document_isolate_failures(self):
        first = self.offer("a", "ZeroBand", row="z")
        last = self.offer("e", "PriorPass")
        manuscript(self.doc, duplicate="ZeroBand")
        r = self.batch(("recheck", first), ("recheck", last), code=2)
        self.assertEqual(r["counts"], {"needs_review":1, "fresh_preview":1})
        manuscript(self.doc, docid="296B4032")
        self.assertEqual(self.batch(("recheck", last), sheet=False, code=2)["counts"], {"needs_review":1})

    def test_no_items_and_unreadable_pair_fail_closed(self):
        r = self.batch(sheet=False, code=2)
        self.assertEqual(r["status"], "invalid_input")
        good = self.offer("a", "IndexStop")
        altered = json.loads((self.d / good[0]).read_text())
        altered["proposal"]["replacement"] = "Other wording."
        bad = self.save("altered.json", altered)
        r = self.batch(("recheck", ("missing", "missing")), ("recheck", (bad, good[1])),
                       ("recheck", good), sheet=False, code=2)
        self.assertEqual(r["counts"], {"invalid_input":2, "fresh_preview":1})


if __name__ == "__main__":
    unittest.main()
