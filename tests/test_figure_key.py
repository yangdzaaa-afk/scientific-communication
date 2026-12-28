import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ENTRY = Path(__file__).parents[1]/"scientific-communication"/"scripts"/"check_figure_key.py"
S = importlib.util.spec_from_file_location("scicomm_figure_key", ENTRY)
K = importlib.util.module_from_spec(S)
S.loader.exec_module(K)

def codes(report):
    return [x["code"] for x in report["findings"]]

class FigureKeyTests(unittest.TestCase):

    def test_oriented_lines_in_an_independent_explicit_key(self):
        src = "Fig. 3(a): Gray vertical lines mark exposure; gray horizontal lines mark the limit."
        cap = "Figure 3a: Horizontal grey lines indicate exposure; vertical grey lines indicate the limit."
        r = K.compare(src, cap)
        self.assertEqual([(f["key"], f["code"]) for f in r["findings"]],
                         [("vertical gray line", "assigned_another_key_meaning"),
                          ("horizontal gray line", "assigned_another_key_meaning")])
        mixed = "(a) Red circles denote the specimen. The dashed vertical line marks the endpoint."
        r = K.compare(mixed, mixed.replace("endpoint", "origin"))
        self.assertEqual(codes(r), ["literal_match", "wording_needs_review"])

    def test_directions_never_become_unconditional_by_dropping_context(self):
        for src, cap in [
            ("Figure 3. Only below freezing:\nVertical dashed lines mark onset.",
             "Figure 3. Only above freezing:\nVertical dashed lines mark onset."),
            ("Dashed vertical lines indicate times shown in Fig. 4.",
             "Dashed vertical lines indicate times shown in Fig. 7."),
            ("(a, c) Time series. The horizontal line denotes the mean.",
             "(b, d) Time series. The horizontal line denotes the mean."),
            ("Blue (raw), red (corrected). A vertical line denotes the endpoint.",
             "Blue (corrected), red (raw). A vertical line denotes the endpoint."),
        ]:
            with self.subTest(source=src):
                r = K.compare(src, cap)
                self.assertEqual(r["status"], "review_required")
                self.assertFalse(any(f["code"] == "literal_match" for f in r["findings"]))

    def test_crossover_is_proven_against_other_source_binding_not_an_nlp_guess(self):
        original = "(a) Open triangles denote inlet; filled triangles denote outlet."
        actual = "(a) Filled triangles denote inlet; open triangles denote outlet."
        report=K.compare(original,actual)
        self.assertEqual(codes(report),["assigned_another_key_meaning"]*2)
        self.assertEqual(report["findings"][0]["other_source_keys"],["filled triangle"])
        self.assertEqual(report["findings"][0]["caption"][0]["quote"],"open triangles denote outlet")

    def test_reused_mark_compares_reference_after_vs_not_shared_prefix(self):
        src='(a) Open diamonds denote bow change vs. the free rim. (b) Open diamonds denote bow change vs. the loaded rim.'
        self.assertEqual(K.compare(src,src)['status'],'explicit_bindings_match')
        r=K.compare(src,src.replace('the loaded rim','the free rim'))
        self.assertEqual([(f['scope'],f['code']) for f in r['findings']],[('a','literal_match'),('b','wording_needs_review')])
        change=r['findings'][1];self.assertEqual(change['source'][0]['literal'],'bow change vs. the loaded rim')
        self.assertEqual(change['caption'][0]['literal'],'bow change vs. the free rim')
        self.assertIn('the loaded rim',change['source'][0]['quote'])

    def test_within_panel_reference_swap_and_parenthetical_comparator(self):
        src='(a) Open triangles indicate drift vs. (b) baseline; filled triangles indicate drift vs. (c) baseline.'
        obs=src.replace('(b) baseline','(TEMP) baseline').replace('(c) baseline','(b) baseline').replace('(TEMP) baseline','(c) baseline')
        r=K.compare(src,obs)
        self.assertEqual(codes(r),['assigned_another_key_meaning']*2)
        self.assertEqual(r['findings'][0]['other_source_keys'],['filled triangle'])

    def test_dangling_comparison_is_not_a_completed_key(self):
        for cmp in ('vs','vs.','VS.','versus'):
            s=f'(a) Open diamonds denote bow change {cmp}'
            r=K.compare(s,s);self.assertEqual(r['status'],'review_required')
            self.assertEqual(r['source_definitions'],0);self.assertIn('reference not stated',r['unparsed']['source'][0]['reason'])
        s='(a) Open diamonds denote bow change vs. (b) Open diamonds denote absolute bow.'
        r=K.compare(s,s);self.assertEqual(codes(r),['literal_match']);self.assertEqual(r['findings'][0]['scope'],'b')
        self.assertEqual(r['unparsed']['source'][0]['scope'],'a')
        split='(a) Open diamonds denote bow change vs.\nthe free rim.'
        self.assertEqual(K.compare(split,split)['status'],'review_required')

    def test_svg_only_reference_drift_stays_on_its_layer_and_panel(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);s=base/'source.txt';c=base/'caption.txt';v=base/'key.svg'
            rows=['Fig. S4a: Open diamonds denote bow change vs. the free rim.','Fig. S4b: Open diamonds denote bow change vs. the loaded rim.']
            s.write_text('\n'.join(rows));c.write_text('\n'.join(rows));v.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text id="key-a">'+rows[0]+'</text><text id="key-b">'+rows[1].replace('loaded','free')+'</text></svg>')
            files=[s,c,v];old=[f.read_bytes() for f in files]
            q=subprocess.run([sys.executable,'-B',str(ENTRY.parent/'review_packet.py'),'--check','keys','--key-source',str(s),'--key-caption',str(c),'--legend-svg',str(v),'--json'],capture_output=True,text=True)
            self.assertEqual(q.returncode,2,q.stderr);hit,=json.loads(q.stdout)['findings']
            self.assertEqual(hit['code'],'wording_needs_review');self.assertIn('written_legend (b)',str(hit))
            self.assertIn('SVG text 2 #key-b',str(hit));self.assertNotIn('#key-a',str(hit))
            self.assertEqual(old,[f.read_bytes() for f in files])

    def test_same_symbol_varies_by_panel_and_only_the_wrong_panel_is_flagged(self):
        s="(a) Asterisks denote adsorbed species.\n(b) Asterisks denote excluded measurements."
        good="Figure 7. (a) * = adsorbed species; (b) * = excluded measurements."
        report=K.compare(s,good)
        self.assertEqual(report["status"],"explicit_bindings_match")
        bad = good.replace("excluded measurements","adsorbed species")
        rows=K.compare(s,bad)["findings"]
        self.assertEqual([(x["scope"],x["code"]) for x in rows],[("a","literal_match"),("b","wording_needs_review")])

    def test_unscoped_cannot_match_either_named_panel(self):
        s="(a) Red lines indicate reference.\n(b) Red lines indicate corrected."
        r=K.compare(s,"Red lines denote corrected.")
        self.assertEqual(codes(r).count("scope_unresolved"),2)
        self.assertNotIn("literal_match",codes(r))

    def test_scoped_source_may_match_explicit_figure_wide_caption(self):
        s="(a) Solid lines represent model.\n(b) Solid lines represent model."
        r=K.compare(s,"For all panels, solid lines represent model.")
        self.assertEqual(r["status"],"explicit_bindings_match")

    def test_conflicting_figure_wide_and_local_definitions_are_not_overridden(self):
        s="(b) Dashed arrows indicate candidate path."
        c="For all panels, dashed arrows indicate candidate path.\n(b) Dashed arrows indicate measured path."
        self.assertIn("ambiguous_binding",codes(K.compare(s,c)))

    def test_source_conflict_not_hidden(self):
        s="(a) Open circles indicate initial. Open circles denote terminal."
        r=K.compare(s,"(a) Open circles indicate initial.")
        self.assertIn("ambiguous_binding",codes(r))

    def test_case_sensitive_scientific_meanings(self):
        self.assertIn("wording_needs_review",codes(K.compare("Blue lines denote CO.","Blue lines denote Co.")))

    def test_paraphrase_not_labeled_wrong(self):
        r=K.compare("Dashed arrows indicate proposed transitions.","Dashed arrows represent hypothetical transitions.")
        self.assertEqual(codes(r),["wording_needs_review"])

    def test_missing_definition_is_not_journal_noncompliance(self):
        r=K.compare("Asterisks denote modeled states.","Experiment was repeated twice.")
        self.assertEqual(codes(r),["definition_not_found"])
        self.assertIn("policy",r["boundary"])

    def test_compound_negated_uncertain_and_joint_clauses_remain_unverified(self):
        for c in ["Filled circles do not denote measured.","Filled circles denote predicted, not measured.",
                  "Filled circles may indicate measured.","Filled circles denote measured only in panel A.",
                  "Filled circles and open circles denote measured and derived, respectively.",
                  "Panels a and b: filled circles denote measured.", "(a)–(b) Filled circles denote measured.",
                  "Filled circles indicate measured, except for run 4."]:
            with self.subTest(c=c):
                r=K.compare("Filled circles denote measured.",c)
                self.assertEqual(r["status"],"review_required");self.assertTrue(r["unparsed"]["caption"])

    def test_plain_no_key_not_a_pass_and_no_assumptions(self):
        for c in ["*H is adsorbed on the surface.","Darker areas correspond to damage.","3 * 4 = 12.",""]:
            with self.subTest(c=c):self.assertEqual(K.compare(c,c)["status"],"review_required")

    def test_chinese_mark_and_scope_without_translation_of_meaning(self):
        s="图2：（a）空心圆点表示进口；实心圆点表示出口。\n（b）虚线箭头表示待验证路径。"
        c="（a）○：进口；●：出口。\n（b）虚线箭头代表待验证路径。"
        r=K.compare(s,c)
        self.assertEqual(r["status"],"explicit_bindings_match")
        self.assertEqual([(z["scope"],z["key"]) for z in r["findings"]],[("a","open circle"),("a","filled circle"),("b","dashed arrow")])

    def test_long_line_splitting_and_new_context(self):
        r=K.compare("(a) Red lines represent calibration, blue lines indicate validation. (b) Open circles denote controls.",
                    "(a) Blue lines indicate validation; red lines denote calibration. (b) Open circles indicate controls.")
        self.assertEqual(r["status"],"explicit_bindings_match")

    def test_literal_strength_drift_does_not_disappear(self):
        r=K.compare("Dotted arrows denote a proposed mechanism.","Dotted arrows denote a measured mechanism.")
        self.assertEqual(codes(r),["wording_needs_review"])

    def test_author_supplied_source_and_absent_source(self):
        r=K.compare("No known mapping.","Asterisks denote significance.")
        self.assertEqual(codes(r),["caption_binding_unverified"])
        self.assertEqual(r["status"],"review_required")

    def test_real_cli_optional_svg_three_way_no_file_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); s=d/"methods.txt"; c=d/"caption.txt"; f=d/"chart.svg"
            text="(a) Open circles denote cooled phase; filled circles denote warmed phase."
            s.write_text(text,encoding="utf-8");c.write_text(text,encoding="utf-8")
            # Chart surface with two plotted native SVG series and a written legend. Only
            # literal text is checked; no assertion is made about circle colors/coordinates.
            f.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 160"><path d="M12 8V93H200" fill="none" stroke="black"/><circle cx="64" cy="60" r="4"/><circle cx="90" cy="42" r="4" stroke="black" fill="white"/><text id="legend" x="10" y="125">(a) Open circles denote warmed phase; filled circles denote cooled phase.</text></svg>',encoding="utf-8")
            before={p:p.read_bytes() for p in (s,c,f)}
            proc=subprocess.run([sys.executable,str(ENTRY),"--source",str(s),"--caption",str(c),"--legend-svg",str(f)],capture_output=True,text=True)
            self.assertEqual(proc.returncode,1)
            r=json.loads(proc.stdout)
            self.assertEqual(codes(r),["literal_match"]*2)
            self.assertEqual(codes(r["written_legend"]),["assigned_another_key_meaning"]*2)
            self.assertEqual(r["written_legend"]["extraction"]["locations"][0]["svg_text_id"],"legend")
            self.assertEqual(before,{p:p.read_bytes() for p in d.iterdir()})

    def test_svg_never_executes_external_content_or_claims_paths_are_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"diagram.svg"
            f.write_text('<svg xmlns="http://www.w3.org/2000/svg"><defs><text>Solid arrows denote retention.</text></defs><g display="none"><text>Dashed arrows denote release.</text></g><path d="M 0 0 L 3 3"/><text><tspan>Open circles denote release.</tspan></text></svg>',encoding="utf-8")
            plain,loc,limits=K.written_svg_legend(f)
            self.assertEqual((plain,loc),("",[]));self.assertTrue(limits)
            f.write_text('<!DOCTYPE svg><svg xmlns="http://www.w3.org/2000/svg"/>',encoding="utf-8")
            with self.assertRaises(ValueError):K.written_svg_legend(f)

    def test_unsupported_key_or_question_does_not_disappear_among_matches(self):
        for clause in ["Arched ribbons denote tensile zones.", "Solid lines denote recovery?", "Solid lines denote recovery？"]:
            with self.subTest(clause=clause):
                r=K.compare("Blue squares denote control.","Blue squares denote control. "+clause)
                self.assertEqual(r["status"],"review_required")
                self.assertTrue(r["unparsed"]["caption"])

    def test_plotted_standalone_glyph_is_not_a_second_key_definition(self):
        r=K.compare("(a) Asterisks denote repeat samples.","*\n(a) * = repeat samples.")
        self.assertEqual(r["status"],"explicit_bindings_match")

    def test_comma_and_only_splits_a_second_explicit_binding(self):
        source="Open circles indicate inlet and outlet averages; filled circles denote repeat observations."
        good="Open circles indicate inlet and outlet averages, and filled circles denote repeat observations."
        self.assertEqual(K.compare(source,good)["status"],"explicit_bindings_match")
        for bad in ["Open circles indicate inlet and outlet averages, and not filled circles denote repeat observations.",
                    "Open circles indicate inlet and outlet averages, and filled circles and squares denote repeat observations, respectively."]:
            with self.subTest(bad=bad):
                r=K.compare(source,bad)
                self.assertEqual(r["status"],"review_required"); self.assertTrue(r["unparsed"]["caption"])

    def test_brief_inputs_can_be_standalone_legends(self):
        r=K.compare("■ = sample S1; □ = sample S2.","Filled squares denote sample S1; open squares denote sample S2.")
        self.assertEqual(r["status"],"explicit_bindings_match")

if __name__=="__main__":
    unittest.main()
