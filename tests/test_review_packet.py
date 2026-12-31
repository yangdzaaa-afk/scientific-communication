"""CLI-only packet checks with synthetic ordinary author attachments."""
from pathlib import Path
import unittest
import json
import hashlib
import os
import subprocess
import sys
import tempfile

SCRIPT=Path(__file__).resolve().parents[1]/"scientific-communication"/"scripts"/"review_packet.py"

class PacketTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.d=Path(td.name)
        self.put("draft.md","Methods\nWe dried the ribbons overnight.\nResults\nTransmission was measured (Figure 4).\n")
        self.put("received.md","Methods\nThe ribbons were dried for 9 h.\nResults\nTransmission was measured (Figure 4).\n")
        self.put("si.md","Figure S6. Detector housing.\nThe geometry is in Figure S6.\n")
        self.put("captions.txt","Figure 4. Fast-trace comparison.\n")
        self.put("reply.txt",'Reviewer 1\nComment 1: State drying duration.\nResponse: The revised manuscript now reads: “The ribbons were dried for 9 h.”\n')
        self.put("source.txt","(a) Open squares represent reference; filled squares represent candidate.\n")
        self.put("caption.txt","(a) Open squares represent reference; filled squares represent candidate.\n")
        self.put("draw.svg",'<svg xmlns="http://www.w3.org/2000/svg"><text id="key">(a) Open squares represent reference; filled squares represent candidate.</text></svg>')
        self.all=["--main","received.md","--previous-main","draft.md","--si","si.md","--captions","captions.txt","--reply","reply.txt","--key-source","source.txt","--key-caption","caption.txt","--legend-svg","draw.svg"]
    def put(self,n,s): (self.d/n).write_text(s,encoding="utf-8")
    def probe(self,argv,astext=False):
        def snap(): return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.d.iterdir() if p.is_file()}
        before=snap()
        q=subprocess.run([sys.executable,"-B",str(SCRIPT),*argv,*([] if astext else ["--json"])],cwd=self.d,capture_output=True,text=True,check=False)
        self.assertEqual(snap(),before)
        return q.returncode,(q.stdout if astext else json.loads(q.stdout))
    def test_deck_and_manuscript_identity_are_separate(self):
        args = ["--panel-facts","facts.json","--panel-caption","excerpt.txt"]
        self.put("deck.pptx","synthetic byte identity")
        record = {"schema":"panel-facts/1","panels":[{"id":"b","n":4,"page":1,"figure_id":"3"}],
                  "deck_sha256": hashlib.sha256((self.d/"deck.pptx").read_bytes()).hexdigest()}
        self.put("facts.json",json.dumps(record))
        self.put("excerpt.txt","Figure 4b: n=4.")
        rc, report = self.probe(args+["--panel-deck","unused.pptx"])
        self.assertEqual((rc, report["coverage"]["panels"]["compared"]),(2,0))
        self.assertEqual(report["findings"][0]["code"],"figure_scope")
        self.assertEqual(report["coverage"]["panels"]["figure_identity"],"mismatch")
        self.put("excerpt.txt","Figure 3b: n=4.")
        with_deck = args+["--panel-deck","deck.pptx"]
        rc, report = self.probe(with_deck)
        self.assertEqual(rc,0)
        scope = report["coverage"]["panels"]
        self.assertEqual((scope["figure_identity"],scope["deck_identity"]),("matched","matched"))
        self.put("deck.pptx","changed")
        rc, report = self.probe(with_deck)
        self.assertEqual((rc, report["coverage"]["panels"]["compared"]),(2,0))
        self.assertEqual(report["findings"][0]["code"],"deck_mismatch")
        del record["deck_sha256"]
        del record["panels"][0]["figure_id"]
        self.put("facts.json",json.dumps(record))
        rc, report = self.probe(args+["--panel-deck","unused.pptx"])
        self.assertEqual((rc, report["findings"][0]["code"]),(2,"deck_missing_digest"))
        rc, report = self.probe(args)
        scope = report["coverage"]["panels"]
        self.assertEqual((rc,scope["compared"],scope["figure_identity"],scope["deck_identity"]),
                         (0,1,"unverified","not_requested"))

    def test_panel_scope_does_not_cross_figures(self):
        args = ["--panel-facts","facts.json","--panel-caption","excerpt.txt"]
        record = {"schema":"panel-facts/1","panels":[{"id":"b","n":4,"page":2}]}
        self.put("facts.json",json.dumps(record))
        for text in ["Figure 1. (b) n=3. Figure 2. Panel b: n=4.",
                     "Figure 1. (b) n=3. Figure 2b: n=4.",
                     "图1。（b）n=3。图2。面板b：n=4。",
                     "图1。（b）n=3。Fig. S2c: n=4.",
                     "Figure 1. (b) n=3. Panel b: n=4.",
                     "图1。（b）n=3。面板b：n=4。"]:
            self.put("excerpt.txt",text)
            rc, result = self.probe(args)
            self.assertEqual(rc,2)
            self.assertEqual(result["coverage"]["panels"]["compared"],0,text)
            self.assertFalse(any(f["priority"]=="check_first" for f in result["findings"]))
        self.put("excerpt.txt","Figure 1. (b) n=4. Panel c: n=3.")
        rc, result = self.probe(args)
        self.assertEqual(result["coverage"]["panels"]["compared"],1)
        self.assertFalse(any(f["priority"]=="check_first" for f in result["findings"]))
        for level, field in [(record,"figure_id"),(record["panels"][0],"figure_number"),(record,"figure")]:
            level[field] = "S1"
            self.put("facts.json",json.dumps(record))
            self.put("excerpt.txt","Figure 1. (b) n=3.")
            self.assertEqual(self.probe(args)[1]["findings"][0]["code"],"figure_scope")
            self.put("excerpt.txt","补充图1。（b）n=3。")
            self.assertEqual(self.probe(args)[1]["findings"][0]["code"],"panel_n_difference")
            del level[field]

    def test_explicit_caption_segments(self):
        args = ["--panel-facts","facts.json","--panel-caption","excerpt.txt"]
        self.put("facts.json", json.dumps({"schema":"panel-facts/1","panels":[
            {"id":"b","error_type":"SD","n":4},{"id":"c","error_type":"SEM","n":3}]}))
        for text in ["Figure 3. (b) Polarization curves. Error bars represent SEM (n = 3). (c) mean ± SEM.",
                     "图3。（b）极化曲线。误差棒表示 SEM（n = 3）。（c）均值 ± SEM。"]:
            self.put("excerpt.txt",text)
            _, report = self.probe(args)
            flags = [f for f in report["findings"] if f["priority"]=="check_first"]
            self.assertEqual([f["code"] for f in flags],["panel_error_type_difference","panel_n_difference"])
            self.assertTrue(all("(b)" in f["message"] for f in flags))
        for text in ["(b) and (c) Error bars represent SEM.", "(b) SEM. (c) Curves. Error bars represent SD.",
                     "(b) A. (c) B. Error bars represent SD (n=4)."]:
            self.put("excerpt.txt",text)
            rc, report = self.probe(args)
            self.assertEqual(rc,2)
            self.assertFalse(any(f["priority"]=="check_first" for f in report["findings"]))

    def test_panel_evidence(self):
        args = ["--panel-facts","facts.json","--panel-caption","excerpt.txt"]
        record = {"schema":"panel-facts/1","panels":[
            {"id":"a","sample":"S1","unit":"mA","error_type":"SD","n":3}]}
        self.put("facts.json",json.dumps(record))
        self.put("excerpt.txt","(a) sample: S2; unit: A; mean ± SEM (n=4).")
        rc, report = self.probe(args)
        self.assertEqual(rc,2)
        self.assertEqual({f["code"] for f in report["findings"]},
                         {"panel_"+k+"_difference" for k in ("sample","unit","error_type","n")})
        for f in report["findings"]:
            self.assertIn("panels[0] (a)",f["evidence"][0]["location"])
            self.assertEqual(f["evidence"][1]["location"],"line 1 (a)")
        self.put("excerpt.txt","（a）样品：S1；单位：mA；均值 ± 标准差；n=3")
        self.assertEqual(self.probe(args)[0],0)
        self.put("excerpt.txt","(a) n=3; n=4; version: v1")
        rc, report = self.probe(args)
        self.assertEqual(rc,2)
        self.assertEqual([f["code"] for f in report["findings"]],["panel_fact_unresolved"]*2)
        self.put("excerpt.txt","(b) n=4")
        self.assertEqual(self.probe(args)[1]["coverage"]["panels"]["state"],"partial")
        self.put("facts.json",'{"schema":"panel-facts/1","panels":[],"panels":[]}')
        self.assertEqual(self.probe(args)[1]["coverage"]["panels"]["state"],"unavailable")
        self.assertEqual(self.probe(args+["--check","anchors","--main","received.md"])[1]
                         ["coverage"]["panels"]["state"],"not_selected")

    def test_manual_answer_location_is_not_the_reviewer_question(self):
        self.put("reply.txt", "Reviewer 2\nComment 1: New instrument?\n"
                 "Response:\nWe have not repeated the experiment.\nThe original result is unchanged.\n"
                 "Comment 2: External data available?\nResponse: None were collected.\n"
                 "Comment 3: What about storage?\n")
        _, report = self.probe(["--check", "response", "--main", "received.md", "--reply", "reply.txt"])
        cards = [f for f in report["findings"] if f["code"] == "manual_answer_review"]
        self.assertEqual([[e.get("location") for e in c["evidence"]] for c in cards],
                         [["line 2", "line 4 – line 5"], ["line 6", "line 7"]])
        self.assertEqual(cards[0]["evidence"][1]["excerpt"],
                         "We have not repeated the experiment. The original result is unchanged.")
        missing = next(f for f in report["findings"] if f["code"] == "missing_response")
        self.assertEqual([e["location"] for e in missing["evidence"]], ["line 8"])

    def test_one_mixed_command_retains_the_selected_specialist_report(self):
        self.put("reply.txt", "Reviewer 1\nComment 1: First change?\nResponse: Not done.\n"
                 "Comment 2: Timing?\nResponse: The revised manuscript now reads: “The ribbons were dried for 9 h.”\n")
        args = ["--main", "received.md", "--previous-main", "draft.md", "--captions", "captions.txt", "--reply", "reply.txt"]
        rc, narrow = self.probe(args + ["--point", "1", "2"])
        _, full = self.probe(args)
        self.assertNotIn("selected_response", full)
        self.assertEqual(narrow["coverage"]["anchors"], full["coverage"]["anchors"])
        self.assertEqual(narrow["coverage"]["response"]["points"], 1)
        self.assertIn("1 other letter item(s) not checked", str(narrow["coverage"]["response"]["limits"]))
        old = subprocess.check_output([sys.executable, "-B", str(SCRIPT.with_name("review_response.py")),
                 "reply.txt", "--main-after", "received.md", "--main-before", "draft.md",
                 "--point", "1", "2", "--json"], cwd=self.d, text=True)
        self.assertEqual(narrow["selected_response"], json.loads(old))
        self.assertEqual((rc,narrow["findings"]), (0, []))
        _, missing = self.probe(args + ["--point", "3", "1"])
        self.assertEqual(missing["coverage"]["response"]["state"], "unavailable")
        self.assertEqual(missing["coverage"]["anchors"], full["coverage"]["anchors"])
        self.assertNotIn("selected_response", missing)
        bad = subprocess.run([sys.executable, "-B", str(SCRIPT), *args, "--check", "anchors", "--point", "1", "2"],
                             cwd=self.d, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("--point requires", bad.stderr)

    def test_point_match_is_not_approval_of_the_reply(self):
        self.put("received.md", "Results\nWe included 12 samples in the primary analysis.\n")
        args = ["--main", "received.md", "--reply", "reply.txt", "--check", "response", "--point", "1", "1"]
        for extra in ("", " Three other samples lacked a reference measurement."):
            self.put("reply.txt", "Reviewer 1\nComment 1: How many samples were included and why were others excluded?\n"
                     "Response: We now state in Results that 12 samples entered the primary analysis." + extra + "\n"
                     "Reviewer 2\nComment 1: How many?\nResponse: We now state in Results that 17 samples entered the primary analysis.\n")
            rc, text = self.probe(args, astext=True)
            self.assertEqual(rc, 0)
            self.assertIn("Selected reply: answer adequacy not assessed.", text)
            self.assertIn("R1.1 cohort count 12 (reply line 3; revised main, results, line 2)", text)
            self.assertNotIn("R2.1", text)
            _, report = self.probe(args)
            self.assertEqual(report["findings"], [])
            self.assertEqual(report["selected_response"]["items"][0]["review"], "manual_answer_review")
        self.assertNotIn("Selected reply:", self.probe(args[:-3], astext=True)[1])
        self.assertNotIn("Matched example:", self.probe(args[:-2]+["2","1"], astext=True)[1])

    def test_intact_mixed_packet(self):
        e,r=self.probe(self.all);self.assertEqual(e,0);self.assertEqual(r["status"],"no_flags_in_checked_subset")
        self.assertEqual(r["findings"],[]);self.assertEqual({k:v["state"] for k,v in r["coverage"].items()},dict.fromkeys(("response","keys","anchors"),"checked"))
        self.assertEqual(r["coverage"]["anchors"]["linked"],2);self.assertEqual(r["coverage"]["response"]["points"],1);self.assertEqual(r["coverage"]["keys"]["written_legend"]["delivered_keys"],2)
    def test_clean_packet_can_still_need_a_named_quantitative_check(self):
        self.put("trace.md","Figure 3b shows the standard deviation of the offset estimates.\n")
        self.put("trace-cap.txt","Figure 3. (b) Shading shows a 95% confidence interval for the offset estimates.\n")
        ec, packet = self.probe(["--main","trace.md","--captions","trace-cap.txt"])
        self.assertEqual((ec, packet["status"], packet["findings"]), (0, "no_flags_in_checked_subset", []))
        tool = SCRIPT.with_name("compare_measurements.py")
        self.assertIn(tool.name, packet["not_assessed"])
        r = subprocess.run([sys.executable, "-B", str(tool), "trace.md", "trace-cap.txt",
                            "--band", "Figure 3b", "--json"], cwd=self.d, capture_output=True, text=True)
        self.assertEqual((r.returncode, json.loads(r.stdout)["status"]), (2, "interval_descriptions_differ"))
    def test_mixed_defects_located_with_distinct_roles(self):
        self.put("received.md","Methods\nWe dried the ribbons briefly.\nResults\nTransmission was measured (Table 4).\n")
        self.put("si.md","Figure S6. Detector housing.\nThe ribbons were dried for 9 h.\n")
        self.put("draw.svg",'<svg xmlns="http://www.w3.org/2000/svg"><text id="mixed">(a) Open squares represent candidate; filled squares represent reference.</text></svg>')
        e,r=self.probe(self.all);self.assertEqual(e,2)
        issues={(i["check"],i["code"]) for i in r["findings"]}
        self.assertNotIn(("response","check_context"),issues)
        self.assertIn(("anchors","no_declaration_in_supplied_text"),issues)
        self.assertIn(("response","only_in_other_revised_file"),issues)
        self.assertIn(("keys","assigned_another_key_meaning"),issues)
        a=next(x for x in r["findings"] if x["check"]=="anchors");self.assertEqual(a["evidence"][0]["location"],"line 4")
        b=next(x for x in r["findings"] if x["check"]=="response");self.assertIn(("si.md","line 2"),[(v["file"],v.get("location")) for v in b["evidence"]])
        c=next(x for x in r["findings"] if x["check"]=="keys");self.assertIn(("draw.svg","SVG text 1 #mixed"),[(v["file"],v["location"]) for v in c["evidence"]])
    def test_partial_requested_check_does_not_hide_other_results(self):
        e,r=self.probe(["--main","received.md","--captions","captions.txt","--check","anchors","--check","response"])
        self.assertEqual((e,r["status"]),(2,"incomplete"));self.assertEqual(r["coverage"]["anchors"]["linked"],1)
        self.assertEqual(r["coverage"]["response"]["state"],"unavailable");self.assertEqual(r["coverage"]["keys"]["state"],"not_selected")
    def test_single_role_does_not_claim_other_checks(self):
        e,r=self.probe(["--main","received.md","--captions","captions.txt"])
        self.assertEqual(e,0);self.assertEqual(r["coverage"]["response"]["state"],"not_supplied");self.assertEqual(r["coverage"]["keys"]["state"],"not_supplied")
    def test_key_unsupported_svg_still_checks_caption(self):
        self.put("caption.txt","(a) Open squares represent candidate; filled squares represent reference.\n")
        e,r=self.probe(["--key-source","source.txt","--key-caption","caption.txt","--legend-svg","absent.svg"])
        self.assertEqual(e,2);self.assertEqual(r["coverage"]["keys"]["state"],"partial")
        self.assertEqual(sorted(x["code"] for x in r["findings"]),["assigned_another_key_meaning"]*2+["legend_unavailable"])
    def test_no_self_corroboration_alias(self):
        e,r=self.probe(["--key-source","source.txt","--key-caption","./source.txt"]);self.assertEqual((e,r["status"]),(2,"incomplete"))
        self.assertIn("same physical file",r["findings"][0]["message"])
    def test_no_automatic_excerpt_or_selection_of_old_document(self):
        e,r=self.probe(["--previous-main","draft.md","--captions","captions.txt","--key-source","source.txt"])
        self.assertEqual(e,2);self.assertEqual(r["coverage"]["keys"]["state"],"unavailable")
        self.assertEqual(r["coverage"]["response"]["state"],"unavailable")
    def test_svg_geometry_only_one_coverage_note(self):
        self.put("draw.svg",'<svg xmlns="http://www.w3.org/2000/svg"><rect x="2" y="6"/><text>reference</text></svg>')
        e,r=self.probe(self.all)
        self.assertEqual((e,r["status"]),(2,"incomplete"))
        self.assertEqual([(i["code"],i["priority"]) for i in r["findings"]],[("no_explicit_written_legend","coverage")])
        self.assertEqual(r["coverage"]["keys"]["caption"]["delivered_keys"],2)
    def test_single_check_ignores_irrelevant_broken_paths(self):
        e,r=self.probe(["--check","keys","--key-source","source.txt","--key-caption","caption.txt","--reply","missing","--main","also-missing.docx"])
        self.assertEqual(e,0);self.assertEqual(r["coverage"]["anchors"]["state"],"not_selected");self.assertEqual(r["coverage"]["response"]["state"],"not_selected")
    def test_multiple_caption_sheets_used_not_last_wins(self):
        self.put("main2.md","Compare Figure 1 with Figure 2.\n")
        self.put("c1.txt","Figure 1. Clockwork.\n")
        self.put("c2.txt","Figure 2. Enclosure.\n")
        e,r=self.probe(["--main","main2.md","--captions","c1.txt","--captions","c2.txt"])
        self.assertEqual(e,0);self.assertEqual(r["coverage"]["anchors"]["linked"],2)
        p=subprocess.run([sys.executable,"-B",str(SCRIPT),"--main","main2.md","--main","draft.md"],cwd=self.d,text=True,capture_output=True)
        self.assertEqual(p.returncode,2);self.assertIn("not multiple alternatives",p.stderr)
    def test_adapter_projects_optional_statement_cards_without_certifying_an_answer(self):
        self.put("reply.txt","Reviewer 7\nComment 1: How many coils entered the primary cohort?\nResponse: We now report in Methods that 19 coils entered the primary cohort.\n")
        self.put("received.md","Methods\nWe compared 18 coils in the primary cohort.\n")
        self.put("draft.md","Methods\nWe compared 18 coils in the primary cohort.\n")
        opts=["--check","response","--reply","reply.txt","--main","received.md","--previous-main","draft.md"]
        e,r=self.probe(opts)
        # Do not fabricate a card on installations with the quotation-only backend.
        raw=subprocess.run([sys.executable,"-B",str(SCRIPT.with_name("review_response.py")),"reply.txt",
                            "--main-after","received.md","--main-before","draft.md","--json"],
                           cwd=self.d,text=True,capture_output=True,check=True)
        cards=json.loads(raw.stdout)["items"][0].get("statement_evidence",[])
        self.assertEqual(r["coverage"]["response"]["statements"],len(cards));self.assertEqual(e,2)
        if cards:
            self.assertEqual(cards[0]["finding"],"different_source_token_inspect_scope")
            hit,=r["findings"];self.assertEqual(hit["priority"],"inspect");self.assertIn("same wording",hit["message"])
            self.assertIn(("received.md","line 2","18"),[(v["file"],v.get("location"),v.get("source_token")) for v in hit["evidence"]])
        else:
            self.assertEqual(r["coverage"]["response"]["state"],"partial")
    def test_section_mismatch_is_not_scientific_verdict(self):
        self.put("reply.txt",'Reviewer 4\nComment 2: Clarify how long.\nResponse: We revised the main manuscript Results to read: “The ribbons were dried for 9 h.”\n')
        e,r=self.probe(["--check","response","--main","received.md","--previous-main","draft.md","--reply","reply.txt"])
        self.assertEqual(e,2);self.assertIn("different_heading_check_location",[x["code"] for x in r["findings"]])
        self.assertEqual(r["findings"][0]["priority"],"inspect")
        self.assertIn(dict(file="received.md",location="line 1",excerpt="Methods"),r["findings"][0]["evidence"])
    def test_section_and_missing_old_boundaries(self):
        e,r=self.probe(["--check","response","--main","received.md","--reply","reply.txt"])
        self.assertEqual(e,0);self.assertIn("no previous version"," ".join(r["coverage"]["response"]["limits"]))
    def test_short_text_no_entire_response_dump(self):
        self.put("reply.txt","Reviewer 3\nComment 1: State the rule.\nResponse:\nComment 2: State equilibration time.\nResponse:\n")
        e,s=self.probe(["--check","response","--reply","reply.txt","--main","received.md","--limit","1"],True)
        self.assertEqual(e,2);self.assertIn("point 1",s);self.assertNotIn("point 2",s);self.assertIn("1 additional finding",s)
    def test_unsupported_response_structure_not_silent(self):
        self.put("reply.txt","We revised the paper, thank you.\n")
        e,r=self.probe(self.all);self.assertEqual((e,r["status"]),(2,"incomplete"))
        self.assertEqual(r["coverage"]["response"]["state"],"unavailable");self.assertEqual(r["coverage"]["keys"]["state"],"checked")
    def test_partial_ambiguous_key_and_manual_response(self):
        self.put("source.txt","(a) Asterisks represent training wells.\n(b) Asterisks represent excluded runs.\n")
        self.put("caption.txt","Asterisks represent training wells.\n")
        self.put("reply.txt","Reviewer 1\nComment 3: Show calibration.\nResponse: We will update this after another run.\n")
        e,r=self.probe(self.all[:-2]);self.assertEqual(e,2);self.assertIn("scope_unresolved",{i["code"] for i in r["findings"]})
        self.assertEqual(r["coverage"]["response"]["state"],"partial");self.assertIn("statistical uncertainty",r["not_assessed"])
        self.assertTrue(any(i["code"]=="manual_answer_review" and i["priority"]=="inspect" for i in r["findings"]))
        self.assertNotIn("check_first",r["counts"])

    def test_bibliography_title_has_different_section_evidence_not_a_missing_quote(self):
        quote='Lined sockets suppressed rattle.'
        self.put('reply.txt','Reviewer 1\nComment 1: Locate the trial wording.\nResponse: We revised the Results section of the manuscript to read: “'+quote+'”')
        self.put('received.md','Results\nOnly rotation counts were recorded in the portable rig.\nReferences\nFictional R1. '+quote)
        args=['--check','response','--main','received.md','--reply','reply.txt']
        code,r=self.probe(args);self.assertEqual(code,2);f,=r['findings'];self.assertEqual(f['code'],'different_heading_check_location')
        self.assertIn('reference-list heading',str(f));self.assertIn(dict(file='received.md',location='line 3',excerpt='References'),f['evidence'])
        self.put('received.md','Results\n'+quote+'\nReferences\nFictional R1. Other title.')
        self.assertEqual(self.probe(args)[1]['findings'],[])
        self.put('received.md','Results\n'+quote+'\nReferences\nFictional R1. '+quote)
        self.assertIn('multiple_target_locations',{f['code'] for f in self.probe(args)[1]['findings']})

if __name__=="__main__":unittest.main()
