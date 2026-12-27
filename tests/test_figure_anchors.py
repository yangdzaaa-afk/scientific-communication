"""Fresh multi-file, read-only fixtures; no Office, network or third-party package required."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from xml.sax.saxutils import escape

SCRIPT = Path(__file__).resolve().parents[1]/"scientific-communication"/"scripts"/"audit_figure_anchors.py"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def para(words):
    return "<w:p>"+"".join("<w:r><w:t xml:space=\"preserve\">"+escape(w)+"</w:t></w:r>" for w in words)+"</w:p>"


def docx(path, body):
    with ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body>{body}<w:sectPr/></w:body></w:document>')


class AnchorsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def file(self, name, content):
        (self.base/name).write_text(content, encoding="utf-8")
        return name

    def call(self, *args, code=0):
        def state():
            return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.base.iterdir() if p.is_file()}
        old=state()
        q=subprocess.run([sys.executable, str(SCRIPT), "--json", *args], cwd=self.base, capture_output=True, text=True)
        self.assertEqual(old,state())
        self.assertEqual(q.returncode,code,(q.stdout,q.stderr))
        return json.loads(q.stdout)

    def test_mixed_main_si_caption_identity(self):
        a=self.file("main.md","We compare the puck faces in Fig. 2b and Table 2.\\n参见图 S2 和补充表 2。".replace("\\n","\n"))
        b=self.file("si.txt","图S2：漂移校正。\\n附表2：各夹具。".replace("\\n","\n"))
        c=self.file("captions.md","## **Figure 2.** Surface map.\\nTable 2: Independent coupons.".replace("\\n","\n"))
        r=self.call("--main",a,"--si",b,"--captions",c)
        self.assertEqual([v["label"] for v in r["linked_mentions"]],["Figure 2","Table 2","Figure S2","Table S2"])
        self.assertEqual([(v["target"]["file"],v["target"]["location"]) for v in r["linked_mentions"]],[(c,"line 1"),(c,"line 2"),(b,"line 1"),(b,"line 2")])
        self.assertEqual(r["linked_mentions"][0]["scope"],"parent_only")
        self.assertEqual(r["linked_mentions"][0]["panel_text"],"b")

    def test_explicit_panel_set_binds_caption_letters_only_and_locates_unknown_member(self):
        main=self.file("main.md","Counts appear in Figure 7(a,c).\nSee Figure 7(b–d).\nSee Figure 7(a,e).")
        caps=self.file("caps.md","Figure 7. Two fields. (a) First. (b) Second. (c) Counts. (d) Area.")
        r=self.call("--main",main,"--captions",caps,code=2)
        self.assertEqual([(x["requested_panels"],x["scope"]) for x in r["linked_mentions"]],
                         [(["a","c"],"caption_panel_labels_only"),(["b","c","d"],"caption_panel_labels_only")])
        f,=r["findings"];self.assertEqual((f["code"],f["missing_panels"]),("panel_label_not_in_caption",["e"]))
        self.assertEqual([(x["file"],x["location"]) for x in f["locations"]],[(main,"line 3"),(caps,"line 1")])

    def test_panel_set_does_not_certify_prose_mixed_or_external_targets(self):
        main=self.file("m.txt","See Figure 2(a,c).\nSee Figure 3(a,c).\nSee Figure 2(a,c) of Ref. 9.\nSee Figure 2(a,c)–4.\nSee Figure 2(a/c).\nSee Figure 2(a,c)e.")
        caps=self.file("c.txt","Figure 2. Compare (a) to (b).\nFigure 3. (a) Start. (b) Middle. (c,d) Together.")
        r=self.call("--main",main,"--captions",caps,code=2)
        self.assertFalse(r["linked_mentions"])
        self.assertCountEqual([f["code"] for f in r["findings"]],
                              ["panel_inventory_unavailable"]*2+["other_or_external_namespace"]+["group_or_compound_label"]*3)
    def test_panel_inventory_cannot_certify_conditions_partial_clauses_or_continuations(self):
        main=self.file("m.txt","See Figure 2(a,c).")
        for body in ("Figure 2. (A) Narrow. (B) Medium, (C) wide.",
                     "Figure 2. (A) Narrow. (B) Medium.\n\n(C) Wide.",
                     "Figure 2. One continuous curve. Gain correction assumes: (a) linear gain; (b) fixed offset."):
            with self.subTest(body=body):
                caps=self.file("cap.txt",body)
                report=self.call("--main",main,"--captions",caps,code=2)
                self.assertEqual([f["code"] for f in report["findings"]],["panel_inventory_unavailable"])
                self.assertFalse(report["linked_mentions"])

    def test_wrong_entity_not_matched_to_same_number(self):
        a=self.file("m.txt","The aperture map is given in Figure S4.")
        b=self.file("s.txt","Table S4. Measured widths.")
        r=self.call("--main",a,"--si",b,code=2)
        self.assertEqual(r["findings"],[{"file":a,"location":"line 1","label":"Figure S4","excerpt":"The aperture map is given in Figure S4.","code":"no_declaration_in_supplied_text","other_labels_same_number":["Table S4"]}])

    def test_duplicate_has_two_source_locations_not_one_arbitrary_winner(self):
        a=self.file("m.md","See Fig. 7.\\nFigure 7. A duplicate heading.".replace("\\n","\n"))
        b=self.file("fig.md","Fig. 7: Another supplied copy.")
        r=self.call("--main",a,"--captions",b,code=2)
        self.assertEqual([x["code"] for x in r["findings"]],["multiple_declarations","ambiguous_target"])
        self.assertEqual([(x["file"],x["location"]) for x in r["findings"][0]["locations"]],[(a,"line 2"),(b,"line 1")])
        self.assertFalse(r["linked_mentions"])

    def test_unqualified_si_not_silently_assigned_to_main(self):
        a=self.file("main.txt","See Fig. 1.\\nFig. 1. Real specimen.".replace("\\n","\n"))
        b=self.file("si.txt","图1：补充文件自己的编号。")
        r=self.call("--main",a,"--si",b,code=2)
        self.assertEqual([x["code"] for x in r["findings"]],["unqualified_number_in_si"])
        self.assertEqual(r["linked_mentions"][0]["target"]["file"],a)

    def test_do_not_invent_groups_decimal_external_or_panel_definitions(self):
        a=self.file("group.md","See Figures 2–400, Fig. 9 of Ref. 7, and Extended Data Fig. 5.\\n另见图2.3。\\nFigure 4(a): Contrast.".replace("\\n","\n"))
        r=self.call("--main",a,code=2)
        self.assertFalse(r["linked_mentions"])
        self.assertEqual([v["code"] for v in r["findings"]],["group_or_compound_label","other_or_external_namespace","other_or_external_namespace","group_or_compound_label","panel_declaration_requires_review","no_checkable_mentions"])

    def test_ordinary_chinese_and_markdown_fences_not_caption_numbers(self):
        fence=chr(96)*3
        a=self.file("m.md",f"示意图没有编号；数据表可编辑。\n{fence}txt\nFigure 4. False.\n{fence}\n见图4。\n图4：正确。")
        r=self.call("--main",a)
        self.assertEqual(len(r["declarations"]),1)
        self.assertEqual(r["linked_mentions"][0]["target"]["location"],"line 6")

    def test_docx_static_runs_and_explicit_skips(self):
        a=self.file("body.txt","See Table 3 and Figure 6.")
        b="caption.docx"
        c1=para(["Ta","ble 3",": Coupon IDs."])
        c2=para(["Figure 6",": Wrong namespace if taken from an embedded table."])
        field='<w:p><w:fldSimple w:instr=" SEQ Figure "><w:r><w:t>Figure 6</w:t></w:r></w:fldSimple></w:p>'
        docx(self.base/b, c1+"<w:tbl><w:tr><w:tc>"+c2+"</w:tc></w:tr></w:tbl>"+field)
        r=self.call("--main",a,"--captions",b,code=2)
        self.assertEqual([x["label"] for x in r["linked_mentions"]],["Table 3"])
        self.assertEqual(r["linked_mentions"][0]["target"],{"file":b,"location":"body paragraph 1"})
        self.assertEqual([v["code"] for v in r["findings"]],["limited_docx_coverage","no_declaration_in_supplied_text"])
        self.assertEqual(r["files"][1]["omitted"],["complex_or_field_paragraphs: 1","nonparagraph_body_blocks: 1"])

    def test_duplicate_path_and_unsupported_input_keep_other_evidence(self):
        a=self.file("main.txt","详见图1。\\n图1：载荷。".replace("\\n","\n"))
        b=self.file("x.pdf","not supported")
        r=self.call("--main",a,"--captions",a,"--si",b,code=3)
        self.assertEqual(sum(v["code"]=="input_error" for v in r["findings"]),2)
        self.assertEqual(len(r["linked_mentions"]),1)

    def test_missing_or_unreadable_does_not_claim_clean(self):
        r=self.call("--main","missing.md",code=3)
        self.assertEqual(r["findings"][0]["code"],"input_error")
        b=self.file("broken.docx","not a Word package")
        r=self.call("--main",b,code=3)
        self.assertEqual(r["status"],"input_error")

    def test_empty_material_is_not_validated(self):
        a=self.file("empty.txt","We describe a figure qualitatively.")
        r=self.call("--main",a,code=2)
        self.assertEqual(r["findings"],[{"code":"no_checkable_mentions"}])

    def test_default_summary_does_not_dump_all_resolved_mentions(self):
        a=self.file("long.md","Figure 1. Original.\n"+"See Fig. 1.\n"*12)
        q=subprocess.run([sys.executable,str(SCRIPT),"--main",a],cwd=self.base,text=True,capture_output=True)
        self.assertEqual(q.returncode,0)
        self.assertEqual(sum(x.startswith("+ ") for x in q.stdout.splitlines()),3)
        self.assertIn("9 further resolved",q.stdout)
        self.assertEqual(len(self.call("--main",a)["linked_mentions"]),12)

    def test_long_line_excerpt_contains_the_actual_identifier(self):
        a=self.file("long.txt","The specimen was held steady. "*12+"See Table S11 for the schedule.")
        r=self.call("--main",a,code=2)
        self.assertIn("Table S11",r["findings"][0]["excerpt"])
        self.assertLess(len(r["findings"][0]["excerpt"]),240)

    def test_explicit_bounded_ranges_expand_interior_member_in_same_namespace(self):
        a=self.file("main.txt","See Figs. S2–S4. Also compare Tables 2 to 3.")
        b=self.file("si.txt","附图2：前。\n附图4：后。")
        c=self.file("cap.txt","Table 2: A.\nTable 3: B.\nFigure 3. Main specimen only.")
        r=self.call("--main",a,"--si",b,"--captions",c,code=2)
        self.assertEqual([x["label"] for x in r["linked_mentions"]],["Figure S2","Figure S4","Table 2","Table 3"])
        self.assertEqual([(x["code"],x["label"]) for x in r["findings"]],[("no_declaration_in_supplied_text","Figure S3")])
        self.assertEqual(r["findings"][0]["via_range"],"Figs. S2–S4")
        self.assertEqual(r["findings"][0]["other_labels_same_number"],["Table 3","Figure 3"])
        self.file(b,"附图2：前。\n附图3：中。\n附图4：后。")
        self.assertEqual(len(self.call("--main",a,"--si",b,"--captions",c)["linked_mentions"]),5)

    def test_explicit_main_mentions_in_si_are_not_supplemental_anchors(self):
        a=self.file("m.txt","Figure 1. Sample map.")
        b=self.file("s.txt","参见正文中的图1。\nCompare main-text Fig. 1.\nSee Figure 1 of the main manuscript.\nFigure 1 (main text) is the map.")
        r=self.call("--main",a,"--si",b)
        self.assertEqual([x["target"]["file"] for x in r["linked_mentions"]],[a]*4)
        self.assertEqual(len(r["declarations"]),1)

    def test_mixed_ranges_do_not_claim_local_links(self):
        a=self.file("m.md","See Figures S2–4.\n见图2-4。\nSee Figures 2–Table S4.\nSee Figs. S4–S2.\nSee Figs. S2–S4, S9.")
        r=self.call("--main",a,code=2)
        self.assertFalse(r["linked_mentions"])
        self.assertEqual([v["code"] for v in r["findings"]],["group_or_compound_label"]*5+["no_checkable_mentions"])

    def test_one_main_context_clause_without_crossing_or_comparing(self):
        a=self.file("m.txt","Figure 1. Map.\nTable S4. Not called.")
        b=self.file("s.txt","The marker in Figure 1 shows its orientation in the main article.\nFig. 1 differs from the value reported in the main article.\nSee the preceding panel.")
        r=self.call("--main",a,"--si",b,code=2)
        self.assertEqual([v["location"] for v in r["linked_mentions"]],["line 1"])
        self.assertEqual(r["linked_mentions"][0]["namespace_basis"],"single_mention_clause_names_main_article")
        self.assertEqual([v["code"] for v in r["findings"]],["unqualified_number_in_si"])
        self.assertEqual(r["counts_by_class"],{"manual_review":1})
        self.assertEqual([v["label"] for v in r["uncalled_declarations_in_scope"]],["Table S4"])
        self.assertEqual(r["context_notes"][0]["location"],"line 3")

    def test_external_range_not_resolved_to_local_same_numbers(self):
        a=self.file("m.txt","See Figures 1–3 of Ref. 2.\nFigure 1. A.\nFigure 2. B.\nFigure 3. C.")
        r=self.call("--main",a,code=2)
        self.assertFalse(r["linked_mentions"])
        self.assertEqual([i["code"] for i in r["findings"]],["other_or_external_namespace","no_checkable_mentions"])

    def test_explicit_same_namespace_lists_find_missing_member(self):
        a=self.file("m.txt","See Figs. S2, S4 and S6.\nTable 6. Main only.")
        b=self.file("s.txt","Figure S2. First.\nFigure S4. Second.")
        r=self.call("--main",a,"--si",b,code=2)
        self.assertEqual([x["label"] for x in r["linked_mentions"]],["Figure S2","Figure S4"])
        self.assertEqual([(x["code"],x["label"]) for x in r["findings"]],[("no_declaration_in_supplied_text","Figure S6")])
        self.assertEqual(r["findings"][0]["via_list"],"Figs. S2, S4 and S6")
        self.assertEqual(r["findings"][0]["other_labels_same_number"],["Table 6"])
        self.file(b,"Figure S2. First.\nFigure S4. Second.\nFigure S6. Third.")
        self.assertEqual(len(self.call("--main",a,"--si",b)["linked_mentions"]),3)

    def test_english_oxford_and_chinese_same_namespace(self):
        a=self.file("m.txt","Compare Tables 2, 4, and 6.\n见图2、4和6。\nSee Supplementary Figures 2, 4, 6.")
        b=self.file("s.txt","附图2：A。\n附图4：B。\n附图6：C。")
        c=self.file("cap.txt","Table 2: A.\nTable 4: B.\nTable 6: C.\nFigure 2. A.\nFigure 4. B.\nFigure 6. C.")
        r=self.call("--main",a,"--si",b,"--captions",c)
        self.assertEqual([v["label"] for v in r["linked_mentions"]],
            ["Table 2","Table 4","Table 6","Figure 2","Figure 4","Figure 6","Figure S2","Figure S4","Figure S6"])

    def test_unsafe_lists_still_do_not_bind_partial_members(self):
        a=self.file("m.txt","See Figs. S2, 4 and S6.\nSee Figs. 2a, 4 and 6.\nSee Figs. 2, 4.5 and 6.\nSee Figs. 2, 4 and 6 of Ref. 1.\nSee Figs. 2, 4 and 6–8.\nSee Figs. 2, 4 and 6 samples.\nSee Figs. 2, 2 and 4.\nFigures 2 and 4: Shared display group.\nSee Fig. 2, 4 and 6.")
        b=self.file("cap.txt","Figure 2. A.\nFigure 4. B.\nFigure 6. C.\nFigure S2. S.\nFigure S6. S.")
        r=self.call("--main",a,"--captions",b,code=2)
        self.assertFalse(r["linked_mentions"])
        self.assertEqual([x["code"] for x in r["findings"]],
            ["group_or_compound_label"]*3+["other_or_external_namespace"]+["group_or_compound_label"]*5+["no_checkable_mentions"])

    def test_unqualified_si_list_needs_explicit_main_namespace(self):
        a=self.file("m.txt","Figure 2. A.\nFigure 4. B.")
        b=self.file("s.txt","See Figures 2 and 4.\nSee main-text Figures 2 and 4.")
        r=self.call("--main",a,"--si",b,code=2)
        self.assertEqual([x["code"] for x in r["findings"]],["unqualified_number_in_si"])
        self.assertEqual([v["location"] for v in r["linked_mentions"]],["line 2","line 2"])

    def test_omitted_word_locations_and_native_field_boundary_are_distinct(self):
        b="current.docx"
        field='<w:p><w:fldSimple w:instr=" REF missing "><w:r><w:t>99</w:t></w:r></w:fldSimple></w:p>'
        marked='<w:p><w:ins w:id="1"><w:r><w:t>Figure 3. Not accepted.</w:t></w:r></w:ins></w:p>'
        table='<w:tbl><w:tr><w:tc>'+para(["Figure 4. Not checked."])+'</w:tc></w:tr></w:tbl>'
        docx(self.base/b,para(["Figure 1. Real."])+table+field+marked+para(["See Fig. 1."]))
        r=self.call("--main",b,code=2)
        f=r["findings"][0]
        self.assertEqual(f["code"],"limited_docx_coverage")
        self.assertEqual([(x["location"],x["reason"]) for x in f["locations"]],
                         [("body block 2","nonparagraph_body_blocks"),("body paragraph 2","complex_or_field_paragraphs"),("body paragraph 3","complex_or_field_paragraphs")])
        self.assertIn("native field markup",f["locations"][1]["detail"])
        self.assertIn("tracked revision markup",f["locations"][2]["detail"])
        self.assertNotIn("99",json.dumps(f));self.assertEqual(f["unlisted_locations"],0)
        self.assertEqual([x["label"] for x in r["linked_mentions"]],["Figure 1"])
        packet=SCRIPT.with_name("review_packet.py")
        q=subprocess.run([sys.executable,str(packet),"--main",b,"--json"],cwd=self.base,capture_output=True,text=True)
        self.assertEqual(q.returncode,2)
        f=json.loads(q.stdout)["findings"][0]
        self.assertEqual(f["code"],"limited_docx_coverage")
        self.assertEqual([x["location"] for x in f["evidence"]],["body block 2","body paragraph 2","body paragraph 3"])
        self.assertIn("native field markup",f["evidence"][1]["coverage_reason"])
        self.assertNotIn("excerpt",f["evidence"][1])

    def test_bounded_omission_locations_and_short_default_summary(self):
        b="heavy.docx";field='<w:p><w:fldSimple w:instr=" REF missing "><w:r><w:t>2</w:t></w:r></w:fldSimple></w:p>'
        docx(self.base/b,field*70)
        r=self.call("--main",b,code=2);f=r["findings"][0]
        self.assertEqual(len(f["locations"]),64)
        self.assertEqual(f["unlisted_locations"],6)
        self.assertEqual(f["locations"][-1]["location"],"body paragraph 64")
        q=subprocess.run([sys.executable,str(SCRIPT),"--main",b],cwd=self.base,capture_output=True,text=True)
        self.assertEqual(q.returncode,2)
        self.assertIn("67 additional omitted locations",q.stdout)
        self.assertNotIn("body paragraph 4",q.stdout)
