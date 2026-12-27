import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ENTRY=Path(__file__).parents[1]/"scientific-communication"/"scripts"/"check_figure_key.py"
spec=importlib.util.spec_from_file_location("numbered_key_tool",ENTRY)
K=importlib.util.module_from_spec(spec);spec.loader.exec_module(K)

class NumberedKeys(unittest.TestCase):
    def test_single_source_heading_retains_panel_and_source_lines(self):
        a="Fig. S3(c) — source key\nTEAL diamonds: polished\nGold stars: etched"
        b="Figure S3c: gold stars indicate polished, and TEAL diamonds represent etched."
        r=K.compare(a,b)
        self.assertEqual([(f['scope'],f['key'],f['source'][0]['line'],f['caption'][0]['line'],f['code']) for f in r['findings']],
                         [('c','teal diamond',2,1,'assigned_another_key_meaning'),('c','gold star',3,1,'assigned_another_key_meaning')])

    def test_spelling_case_and_spacing_do_not_change_source_meanings(self):
        a="Figure 12A — marker key\nNAVY   pentagons: CO\nMagenta hexagons: Co"
        b="Figure 12(a): navy pentagons indicate\u00a0CO; magenta hexagons represent Co."
        r=K.compare(a,b)
        self.assertEqual(r['status'],'explicit_bindings_match')
        self.assertEqual({f['source'][0]['literal'] for f in r['findings']},{'Co','CO'})

    def test_markdown_gap_after_explicit_heading_vs_end_of_section(self):
        a="Fig. S3b — source key\n\nBrown boxes: calibration\n\nPink stars: sentinel"
        b="Figure S3(b): brown box denotes calibration.\nPink stars denote sentinel."
        r=K.compare(a,b)
        self.assertEqual([f['scope'] for f in r['findings']],['b','unscoped'])
        self.assertEqual(r['status'],'explicit_bindings_match')

    def test_same_mark_allowed_different_values_in_different_panels(self):
        a="Fig. 4b: Amber squares represent short fibers.\nFig. 4c: Amber squares represent long fibers."
        b="Fig. 4(b): Amber squares indicate short fibers.\nFig. 4(c): Amber squares indicate long fibers."
        self.assertEqual(K.compare(a,b)['status'],'explicit_bindings_match')
        self.assertNotEqual(K.compare(a,b.replace('4(c)','4(b)'))['status'],'explicit_bindings_match')

    def test_different_figure_id_same_letter_cannot_match(self):
        source="Figure S1b: Amber triangles denote group A."
        for prefix in ["Figure S2b:","Figure 1b:","Figure S01b:"]:
            with self.subTest(prefix=prefix):
                r=K.compare(source,prefix+" Amber triangles denote group A.")
                self.assertEqual([x['code'] for x in r['findings']],['scope_unresolved'])
                self.assertEqual(r['status'],'review_required')

    def test_spelled_out_supplement_is_not_the_main_figure_after_reallocation(self):
        rows="\n(a) Open triangles denote first pass.\n(b) Filled triangles denote return pass."
        for label in ("Supplementary Figure 2", "Supplemental Fig. 2", "Supporting Information Figure S2",
                      "SI Fig. 2","附图2","补充材料图2"):
            with self.subTest(label=label):
                r=K.compare("Figure 2: Key"+rows,label+": Key"+rows)
                self.assertEqual(r["status"],"review_required")
                f,=r["findings"];self.assertEqual(f["figure_ids"],["2","S2"])
                self.assertEqual(f["source"][0]["quote"],"Figure 2: Key")
                self.assertEqual(f["caption"][0]["line"],1)
                same=K.compare("Fig. S2: Key"+rows,label+": Key"+rows)
                self.assertEqual(same["status"],"explicit_bindings_match")
        for main in ("Main Figure 2","Main-text Figure 2","正文图2","主文图2"):
            self.assertEqual(K.compare(main+". Key"+rows,"Supplementary Figure 2. Key"+rows)["status"],"review_required")
            self.assertEqual(K.compare("Figure 2. Key"+rows,main+". Key"+rows)["status"],"explicit_bindings_match")
        for sep in (" ", "\u00a0"):
            spaced="Fig. S"+sep+"2(c): Blue circles denote run X."
            self.assertEqual(K.compare(spaced,"Fig. S2c: Blue circles denote run X.")["status"],"explicit_bindings_match")
            r=K.compare(spaced,"Fig. 2c: Blue circles denote run X.")
            self.assertEqual(r["findings"][0]["source"][0]["quote"],spaced)
        contradiction="Main-text Figure S2. Key"+rows
        self.assertEqual(K.compare(contradiction,contradiction)["status"],"review_required")
        # Keep the pre-existing identity veto for undelimited line-leading numbers;
        # they are not valid declarations and must not produce local mark matches.
        for first,second in (("Figure 2 Key","Figure 3 Key"),("Figure 2 Key","Supplementary Figure 2 Key"),
                             ("Figure 2. Key","Figure 3 shows an unrelated readout")):
            r=K.compare(first+rows,second+rows)
            self.assertEqual([f["code"] for f in r["findings"]],["scope_unresolved"])
            self.assertTrue(r["unparsed"]["caption"])
        self.assertEqual(K.compare("Fig. S2b: Blue circles denote run X.",
            "Supplementary Figure 2(b): Blue circles denote run X.")["status"],"explicit_bindings_match")
        self.assertEqual(K.compare("Fig. S2b: Blue circles denote run X.",
            "Supplementary Figure 2(b)–(c): Blue circles denote run X.")["status"],"review_required")

    def test_unnumbered_author_key_cannot_hide_conflicting_caption_and_svg_id(self):
        from xml.etree import ElementTree as ET
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);src=d/"key.txt";cap=d/"caption.txt";svg=d/"figure.svg"
            row="(c) Blue circles denote run X."
            src.write_text(row);cap.write_text("Figure 4. Key\n"+row)
            def execute(head,scripts):
                root=ET.Element("svg",xmlns="http://www.w3.org/2000/svg")
                for id,v in (("figure-id",head),("mark",row)):ET.SubElement(root,"text",id=id).text=v
                svg.write_bytes(ET.tostring(root,encoding="utf-8"))
                return subprocess.run([sys.executable,str(ENTRY.parent/scripts[0]),*scripts[1:]],
                                      text=True,capture_output=True)
            direct=["check_figure_key.py","--source",str(src),"--caption",str(cap),"--legend-svg",str(svg)]
            packet=["review_packet.py","--check","keys","--key-source",str(src),"--key-caption",str(cap),"--legend-svg",str(svg),"--json"]
            for args,rc in ((direct,1),(packet,2)):
                a=execute("Supplementary Figure 4. Key",args);self.assertEqual(a.returncode,rc,a.stdout+a.stderr)
                payload=json.loads(a.stdout)
                if args is direct:
                    h=payload["figure_identity_conflict"]
                    self.assertEqual([h[side][0]["literal"] for side in ("caption","written_legend")],["4","S4"])
                else:
                    f,=payload["findings"];self.assertEqual(f["code"],"scope_unresolved")
                    self.assertEqual([v["location"] for v in f["evidence"]],["line 1","SVG text 1 #figure-id"])
                for sep in (" ", "\u00a0"):
                    spaced="Fig. S"+sep+"4. Key"
                    q=execute(spaced,args);self.assertEqual(q.returncode,rc)
                    if args is direct:
                        v=json.loads(q.stdout)["figure_identity_conflict"]["written_legend"][0]
                        self.assertEqual((v["literal"],v["quote"]),("S4"," ".join(spaced.split())))
                    cap.write_text("Figure S4. Key\n"+row)
                    self.assertEqual(execute(spaced,args).returncode,0)
                    cap.write_text("Figure S04. Key\n"+row)
                    self.assertEqual(execute(spaced,args).returncode,rc)
                    cap.write_text("Figure 4. Key\n"+row)
                self.assertEqual(execute("See Fig. S 4 for details.",args).returncode,0)
                self.assertEqual(execute("Figure 4. Key",args).returncode,0)
                # Unnumbered excerpt and incidental prose are not figure headings.
                self.assertEqual(execute("Marker key",args).returncode,0)
                self.assertEqual(execute("See Supplementary Figure 4 for acquisition details",args).returncode,0)

    def test_no_interpretation_of_colour_names_as_synonyms(self):
        for a,b in [('amber square','orange square'),('teal diamond','cyan diamond'),('magenta hexagon','purple hexagon'),
                    ('violet star','violet dot'),('red dot','red circle')]:
            with self.subTest(a=a,b=b):
                r=K.compare(a+': sample M',b+': sample M')
                self.assertEqual((r['source_definitions'],r['caption_definitions']),(1,1))
                self.assertNotIn('literal_match',[x['code'] for x in r['findings']])

    def test_colours_alone_and_unsupported_combinations_do_not_bind(self):
        for text in ['Amber denotes run 1.', 'Amber and teal squares indicate group A.',
                     'Fig. 1b–d: Amber squares represent group B.', 'Fig. 1b and 1c: Amber squares represent group B.',
                     'Fig. 1b: (c) Amber squares denote group B.', 'Fig. 1b: For all panels, amber squares denote group B.',
                     'Amber squaresdenote sample A.', 'Amber squares denoteCo.']:
            with self.subTest(text=text):
                self.assertEqual(K.compare(text,text)['status'],'review_required')

    def test_no_inference_from_unrelated_header_or_crossed_paragraph(self):
        for u in ['Fig. 1b — interpretation of a different problem\nAmber triangles indicate batch T.',
                  'Fig. 1b — marker key\nA new result begins here.\nAmber triangles indicate batch T.']:
            with self.subTest(u=u):self.assertNotIn('literal_match',[x['code'] for x in K.compare('Fig. 1b: Amber triangles denote batch T.',u)['findings']])

    def test_english_numbered_header_with_chinese_definitions(self):
        r=K.compare('图 S2c：琥珀色方块表示对照件；青色三角形表示分析件。',
                    'Fig. S2(c): 琥珀色方块代表对照件；青色三角形代表分析件。')
        self.assertEqual(r['status'],'explicit_bindings_match')
        self.assertEqual({x['scope'] for x in r['findings']},{'c'})

    def test_long_caption_scope_is_local_and_single_figure(self):
        a="Figure 1b: Blue circles denote vapor.\nBlue circles denote residue."
        b="Figure 1(b): Blue circles indicate vapor.\nBlue circles indicate residue."
        self.assertEqual([x['scope'] for x in K.compare(a,b)['findings']],['b','unscoped'])

    def test_only_label_only_svg_not_a_real_written_defect(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t); a=d/'author.txt'; b=d/'caption.txt'; svg=d/'legend.svg'
            a.write_text('Figure 1b — author-approved encoding\nBlue circles: up\nAmber squares: down')
            b.write_text('Figure 1b: Blue circles indicate up; amber squares indicate down.')
            svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><circle r="3" fill="blue"/><text>up</text><rect height="5" width="5" fill="orange"/><text>down</text></svg>')
            originals={p:p.read_bytes() for p in d.iterdir()}
            p=subprocess.run([sys.executable,str(ENTRY),'--source',str(a),'--caption',str(b),'--legend-svg',str(svg)],capture_output=True,text=True)
            self.assertEqual(p.returncode,1)
            r=json.loads(p.stdout); self.assertEqual([f['code'] for f in r['findings']],['literal_match']*2)
            self.assertFalse(r['written_legend']['findings']);self.assertEqual(r['written_legend']['caption_definitions'],0)
            self.assertIn('no geometry-to-label', r['written_legend']['extraction']['limitations'][0])
            self.assertEqual(originals,{p:p.read_bytes() for p in d.iterdir()})

if __name__=='__main__':unittest.main()
