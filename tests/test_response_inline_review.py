"""Author-authored controls independent of the frozen gallery-lighting replay."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1]/"scientific-communication/scripts/review_response.py"


class InlineResponseControls(unittest.TestCase):
    def run_case(self, letter, main, old=None, si=None):
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory)
            files={"reply.md":letter, "main.md":main}
            if old is not None: files["old.md"]=old
            if si is not None: files["si.md"]=si
            for name,s in files.items(): (d/name).write_text(s,encoding="utf-8")
            args=[sys.executable,"-B",str(SCRIPT),str(d/"reply.md"),"--main-after",str(d/"main.md"),"--json"]
            if old is not None: args.extend(["--main-before",str(d/"old.md")])
            if si is not None: args.extend(["--si-after",str(d/"si.md")])
            r=subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual({f.name:f.read_text(encoding="utf-8") for f in d.iterdir()},files)
            return json.loads(r.stdout)

    def test_material_and_named_set_bind_unquoted_section_comparisons(self):
        letter=("Reviewer #3: How many resonators? Give the spectrum pointer.\n"
                "Response: We report in Methods that 18 resonators were included in the primary analysis. "
                "The revised Results section refers readers to Table 4.")
        main=("# Methods\nWe retained 18 steel resonators for the primary analysis.\n"
              "We retained 17 steel resonators for the final comparison.\n"
              "We retained 18 steel coupons for the primary analysis.\n"
              "# Results\nThe spectra are summarized in Table 7.\n"
              "# Discussion\nRead Table 4 for an unrelated simulation.")
        current=self.run_case(letter,main,old=main)["items"][0]
        self.assertEqual(current["comment"],"unnumbered")
        self.assertEqual(current["checks"],[])    # no imaginary replacement quotation
        a,b=current["statement_evidence"]
        self.assertEqual(a["finding"],"matching_source_token")
        self.assertEqual(b["finding"],"different_source_token_inspect_scope")
        self.assertEqual(b["source_evidence"]["main_after"][0]["location"],"line 6")
        self.assertEqual(a["same_sentence_in_prior_section"],["line 2"])

    def test_competing_sets_unsupported_conditions_and_tables_do_not_certify(self):
        letter=("Reviewer 2: Final wafer denominator?\nResponse: We specify in Methods that "
                "39 wafers were used in the final cohort. Our revised Results refer readers to Table S2.")
        for extra in ("We evaluated 39 treated wafers in the final cohort.",
                      "In the final cohort, 39 of the wafers belonged to the other arm.",
                      "We compared 38 wafers for the final cohort."):
            m=("Methods\nWe examined 40 wafers in the final cohort.\n"+extra+
               "\nResults\nThe data are presented in Table S6.\nFor the validation analysis see Table S2.")
            with self.subTest(extra=extra):
                a,b=self.run_case(letter,m)["items"][0]["statement_evidence"]
                self.assertEqual([a["finding"],b["finding"]],["inspect_scope_or_missing_source"]*2)

    def test_future_negation_caption_and_unrelated_numerals_not_promoted(self):
        body="Methods\nThe spare part cost 24 credits.\nResults\nData are reported in Table S1."
        letter=("Reviewer 1: Describe dilution.\nResponse: We will state in Methods that 24 discs entered the final comparison. "
                "The original Results refer readers to Table S1. Figure 2 shows 24 cycles.\n"
                "Reviewer 2: Give the count.\nResponse: We state in Methods that 24 discs entered the final comparison.")
        a,b=self.run_case(letter,body)["items"]
        self.assertNotIn("statement_evidence",a)
        c,=b["statement_evidence"]
        self.assertEqual(c["finding"],"inspect_scope_or_missing_source")
        self.assertEqual(c["source_evidence"]["main_after"],[])
        self.assertNotIn("same_sentence_in_prior_section",c)

    def test_ambiguous_and_missing_response_alignment_remains_manual(self):
        for letter in (
            "Reviewer 2: List the material.\n1) Count\n2) Preparation\nResponse: We revised the manuscript to read: “Quartz.”",
            "Reviewer 2: List the material.\nResponse: Quartz.\nResponse: We revised the manuscript to read: “Quartz.”",
            "Reviewer 2: List the material. Response: We revised the manuscript to read: “Quartz.”",
            "Reviewer 2: List the material.\nResponse: Quartz.\nReviewer 2: Give acquisition details.\nResponse: We revised the manuscript to read: “Quartz.”",
        ):
            with self.subTest(letter=letter):
                rep=self.run_case(letter,"Quartz.")
                self.assertTrue(rep["letter_warnings"])
                self.assertTrue(all(i["review"]=="manual_block_alignment" and not i["checks"] for i in rep["items"]))
        rep=self.run_case("审稿人 3：交代测量方法。\n回复：我们已将正文修改为：“采用独立试样。”\n审稿人 4：交代温度。","采用独立试样。")
        self.assertEqual(rep["items"][0]["checks"][0]["finding"],"located_no_before_copy")
        self.assertEqual(rep["items"][1]["review"],"missing_response")
