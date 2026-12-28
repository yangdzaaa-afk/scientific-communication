import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.sax.saxutils import escape
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scientific-communication/scripts/review_response.py"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def p(s):
    return "<w:p><w:r><w:t>" + escape(s) + "</w:t></w:r></w:p>"


def docx(file, body):
    # Minimal real OPC package; document relationships do not reference external resources.
    with ZipFile(file, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", '<w:document xmlns:w="'+W+'"><w:body>'+body+'</w:body></w:document>')
    return file


class ResponseAudit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def txt(self, name, body):
        path = self.tmp / name
        path.write_text(body, encoding="utf-8")
        return path

    def check(self, letter, after, *args, ok=True):
        inputs = {p:p.read_bytes() for p in self.tmp.iterdir() if p.is_file()}
        result = subprocess.run([sys.executable, str(SCRIPT), str(letter), "--main-after", str(after), "--json", *map(str,args)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if ok else 2, result.stderr)
        self.assertEqual(inputs, {p:p.read_bytes() for p in self.tmp.iterdir() if p.is_file()})
        return json.loads(result.stdout) if ok else result.stderr

    def test_exact_points_match_full_items_without_searching_unselected_quotes(self):
        from unittest.mock import patch
        sys.path.insert(0, str(SCRIPT.parent))
        try:
            import review_response as rr
        finally:
            sys.path.pop(0)
        after=self.txt("main.txt","Results\nThe head width was 18 mm.")
        si=self.txt("si.txt","Methods\nFive tiles were read ten times each.")
        names=[("2","1","Not requested."),("2","3","The head width was 18 mm."),
               ("3","1","Five tiles were read ten times each."),("3","3.1","Another point.")]
        letter=self.txt("reply.txt","\n".join(
            f"Reviewer {r}\nComment {n}: Where?\nResponse: The revised "+("SI" if r=="3" else "manuscript")+f" now reads: “{q}”"
            for r,n,q in names))
        docs={"main_after":rr.source(after),"si_after":rr.source(si)}; src=rr.source(letter)
        all_items=rr.audit(src,docs)["items"]; calls=[]; original=rr.Source.hits
        def hit(instance,q):
            calls.append(q)
            return original(instance,q)
        with patch.object(rr.Source,"hits",hit):
            limited=rr.audit(src,docs,[("3","1"),("2","3")])
        self.assertEqual(limited["items"],all_items[1:3])  # letter order, including locations
        self.assertEqual(limited["selection"]["other_letter_items_not_checked"],2)
        self.assertEqual(calls,[names[1][2]]*2+[names[2][2]]*2)
        cli=self.check(letter,after,"--si-after",si,"--point","3","3.1")
        self.assertEqual(cli["items"],all_items[3:])
        for bad in [[("2","3-4")],[("II","3")],[("9","1")],[("2","3"),("2","3")]]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):rr.audit(src,docs,bad)
        for extra in ("Reviewer 2\nComment 3: Duplicate.", "Response to Reviewers 2 and 3\nComment 3: Joint."):
            ambiguous=rr.source(self.txt("ambiguous.txt",letter.read_text()+"\n"+extra))
            with self.subTest(extra=extra),patch.object(rr.Source,"hits",side_effect=AssertionError),self.assertRaises(ValueError):
                rr.audit(ambiguous,docs,[("2","3")])

    def test_response_to_reviewer_heading_keeps_numbered_points_separate(self):
        main=self.txt("main.txt","Each specimen contributed one paired change.")
        letter=docx(self.tmp/"reply.docx",p("Response to Reviewer 1")+p("Comment 1: Clarify the pairing.")+
                    p("Response: The revised manuscript now reads: “Each specimen contributed one paired change.”")+
                    p("Responses to Reviewer 2")+p("Comment 1: Explain the missing value.")+p("Response: Not measured.")+
                    p("Response to Reviewer A")+p("Comment 1: Add data.")+p("Response: No new experiment."))
        report=self.check(letter,main)
        self.assertEqual([(i["reviewer"],i["comment"]) for i in report["items"]],[("1","1"),("2","1"),(None,"1")])
        self.assertEqual(report["items"][0]["checks"][0]["finding"],"located_no_before_copy")
        self.assertIn("unsupported",report["letter_warnings"][0]["reason"])

    def test_quote_lookup_matches_ordinary_unicode_spacing_not_different_values_or_fragments(self):
        # Keep literal case, lookarounds and original paragraph coordinates.
        text="Methods\n\tA+B\u00a0was\u2003recorded.\n115 min\n−15 min\n15\tmin\nBETA alpha\nBeta alphabet\nBeta\u202falpha"
        main=self.txt("main.txt",text)
        letter=self.txt("reply.txt","Reviewer 1\n"+"\n".join(
            "Comment "+str(i)+": Where?\nResponse: The revised manuscript now reads: “"+q+"”"
            for i,q in enumerate(("A+B was recorded.","15 min","Beta alpha"),1)))
        items=self.check(letter,main)["items"]
        self.assertEqual([i["checks"][0]["locations"]["main_after"] for i in items],
                         [["line 2"],["line 5"],["line 8"]])
    def test_quote_does_not_drop_attached_unicode_unit_or_species_suffix(self):
        quotes = ('The area was 3 cm', 'Water was H', 'O', 'Units: g m⁻',
                  'The area was 3 cm²', 'Water was H₂O', 'Units: g m⁻² d⁻¹')
        body = 'The area was 3 cm². Water was H₂O. Units: g m⁻² d⁻¹.'
        letter = self.txt('reply.txt', 'Reviewer 4\nComment 2: Where?\nResponse:\n'+'\n'.join(
            'The revised manuscript now reads: “'+q+'”' for q in quotes))
        for main in (self.txt('main.txt',body), docx(self.tmp/'main.docx',p(body))):
            checks = self.check(letter,main,'--point','4','2')['items'][0]['checks']
            self.assertEqual([(c['quote'],c['finding']) for c in checks],
                             list(zip(quotes,['not_located_in_target']*4+['located_no_before_copy']*3)))

    def test_numbered_prose_quote_with_a_sentence_period_stays_in_the_manuscript(self):
        q="The final sample count was 24"
        letter=docx(self.tmp/"reply.docx",p("Reviewer 1")+p("Comment 1: State the final count.")+
                    p('Response: The revised manuscript now reads: “'+q+'”'))
        before=docx(self.tmp/"before.docx",p("Results")+p(q[:-2]+"19."))
        main=docx(self.tmp/"main.docx",p("Results")+p(q+"."))
        si=docx(self.tmp/"si.docx",p("Methods")+p(q+" in the calibration subset."))
        def finding():
            return self.check(letter,main,"--main-before",before,"--si-after",si)["items"][0]["checks"][0]
        for suffix in (".", ".  ", ". Next, we checked the IDs.", ".”"):
            with self.subTest(suffix=suffix):
                docx(main,p("Results")+p(q+suffix))
                got=finding()
                self.assertEqual(got["finding"],"located_after_only")
                self.assertEqual(got["locations"],{"main_after":["body paragraph 2"],"si_after":["body paragraph 2"]})
        # The broadened boundary is not an identifier prefix, a truncated
        # decimal or an ambiguous spaced dotted number.
        for suffix in (".5", ".0", ".3.2", ".A", "_B", "E3", "...", ". 5"):
            with self.subTest(suffix=suffix):
                docx(main,p("Results")+p(q+suffix))
                got=finding()
                self.assertEqual(got["finding"],"only_in_other_revised_file")
                self.assertNotIn("main_after",got["locations"])
        bare=docx(self.tmp/"bare.docx",p("Reviewer 1")+p("Comment 1: Locate this token.")+
                  p('Response: The revised manuscript now reads: “24”'))
        docx(main,p("Methods")+p("24. Prepare the blank."))
        self.assertEqual(self.check(bare,main)["items"][0]["checks"][0]["finding"],"not_located_in_target")

    def test_reviewer_heading_wrappers_and_unidentified_addressees(self):
        main=self.txt("main.md","The mirror was realigned.")
        headings=["Reviewer 1","## **Response to Reviewer 2**","Response to the Editor",
                  "__Responses to Reviewer 3__","Response to Reviewer II","Reviewer 4"]
        letter=self.txt("reply.md","\n".join(
            line for h in headings for line in (h,"Comment 1: Describe alignment.",
            "Response: We retained the original description.")))
        report=self.check(letter,main)
        self.assertEqual([i["reviewer"] for i in report["items"]],["1","2",None,"3",None,"4"])
        self.assertTrue(all(i["response_text"]=="We retained the original description." for i in report["items"]))
        self.assertEqual([w["text"] for w in report["letter_warnings"] if "text" in w],
                         ["Response to the Editor","Response to Reviewer II"])

    def test_collective_addressee_does_not_inherit_singular_identity(self):
        main=self.txt("main.md","No repeat was conducted.")
        for collective in ("Response to Reviewers 2 and 3", "## **Responses to the Reviewers**",
                           "Reviewers 2 & 3"):
            with self.subTest(collective=collective):
                letter=self.txt("reply.md","Reviewer 1\nComment 1: Explain.\nResponse: We refer to the reviewers here.\nResponse to reviewers was handled separately.\n"+
                                collective+"\nComment 2: Repeat?\nResponse: No.\nReviewer 4\nComment 1: Clarify.\nResponse: Done.")
                report=self.check(letter,main)
                self.assertEqual([i["reviewer"] for i in report["items"]],["1",None,"4"])
                self.assertIn(collective,[w.get("text") for w in report["letter_warnings"]])
                self.assertIn("Response to reviewers was handled separately.",report["items"][0]["response_text"])

    def test_cross_file_science_and_reviewer_identity(self):
        ms = docx(self.tmp/'revised.docx', p('Recorded at 0.60 V versus RHE.')+p('Technical repeats shared a coupon.')+p('Common text.')+p('Common text.'))
        old = self.txt('submitted.md', 'Technical repeats shared a coupon.\nRecorded at 0.06 V versus RHE.')
        si = docx(self.tmp/'SI.docx', '<w:tbl><w:tr><w:tc>'+p('The independent unit was the coupon.')+'</w:tc></w:tr></w:tbl>')
        lines = ['Reviewer 1','Comment 1: Give the potential and reference.','Response: We revised the manuscript to read: “Recorded at 0.60 V versus RHE.”','Comment 2: Clarify repeats.','Response: The revised manuscript now reads:','“Technical repeats shared a coupon.”','Comment 3: State the independent unit in the main text.','Response: We have added this sentence to the manuscript: “The independent unit was the coupon.”','Reviewer 2','Comment 1: State the independent unit in the SI.','Response: The revised SI now reads: “The independent unit was the coupon.”','Comment 2: Explain the outlier.','Response: We cannot exclude fixture drift.','Comment 3: Include raw calibration.','Comment 4: Clarify duplicate wording.','Response: We updated the manuscript to read: “Common text.”']
        reply = docx(self.tmp/'letter.docx', ''.join(p(s) for s in lines))
        rep = self.check(reply,ms,'--main-before',old,'--si-after',si)
        items = rep['items']
        self.assertEqual([(i['reviewer'],i['comment']) for i in items],[('1','1'),('1','2'),('1','3'),('2','1'),('2','2'),('2','3'),('2','4')])
        self.assertEqual([c['finding'] for i in items for c in i['checks']],['located_after_only','already_in_before','only_in_other_revised_file','located_no_before_copy','multiple_target_locations'])
        self.assertEqual(items[2]['checks'][0]['locations'],{'si_after':['body paragraph 1']})
        self.assertEqual([i['review'] for i in items[4:6]],['manual_answer_review','missing_response'])

    def test_chinese_and_fail_closed_cues(self):
        after = self.txt('正文.txt','峰值位于 0.60 V。\n115 min\n−15 min')
        reply = self.txt('答复.txt','审稿人 1\n意见 1：说明电位。\n回复：我们已将正文修改为：“峰值位于 0.60 V。”\n意见 2：补充说明。\n回复：我们计划将正文修改为：“峰值位于 0.60 V。”\n意见 3：修改时间。\n回复：We updated the manuscript to read: “15 min”\n意见 4：说明区别。\n回复：We have not revised the manuscript to read: “115 min”\n意见 5：列出之前的句子。\n回复：The original manuscript states: “115 min”\n意见 6：修订两文件。\n回复：We revised the manuscript and SI to read: “115 min”\n意见 7：写进附件。\n回复：The revised SI now reads: “Timing.”')
        a = self.check(reply,after)['items']
        self.assertEqual(a[0]['checks'][0]['finding'],'located_no_before_copy')
        self.assertEqual(a[2]['checks'][0]['finding'],'not_located_in_target')
        for j in (1,3,4,5):
            self.assertEqual(a[j]['checks'],[])
            self.assertTrue(a[j]['unclassified_quotes'])
        self.assertEqual(a[6]['checks'][0]['finding'],'target_not_supplied')

    def test_decimal_point_ids_and_ambiguous_headings_are_not_silently_merged(self):
        ms=self.txt('revised.txt','Some text.')
        reply=self.txt('reply.txt','Reviewer 1\nComment 2.1: Explain.\nResponse: Clarified.\nComment 2.2: Detail.\nResponse: Retained.\nReviewer A\nComment 2.2: Retest?\nResponse: No changes.\nComment 2.2: Repeated number.\nResponse: Later.')
        rep=self.check(reply,ms)
        self.assertEqual([(item['reviewer'],item['comment']) for item in rep['items']],
                         [('1','2.1'),('1','2.2'),(None,'2.2'),(None,'2.2')])
        self.assertEqual(len(rep['letter_warnings']),3)
        self.assertEqual(rep['items'][1]['response_text'],'Retained.')

    def test_literal_hit_can_be_in_the_wrong_section(self):
        ms=docx(self.tmp/'revised.docx',p('Methods')+p('Recorded in triplicate.')+p('Discussion')+p('The test order was fixed.'))
        letter=self.txt('reply.txt','Reviewer 1\nComment 1: Put the test order in Methods.\nResponse: We revised the Methods section of the manuscript to read: “The test order was fixed.”\nComment 2: Identify repeats in Methods.\nResponse: We revised the Methods section of the manuscript to read: “Recorded in triplicate.”')
        a=self.check(letter,ms)['items']
        self.assertEqual(a[0]['checks'][0]['section_evidence']['check'],'different_heading_check_location')
        self.assertEqual(a[1]['checks'][0]['section_evidence']['check'],'matching_heading')
        self.assertEqual(a[0]['checks'][0]['section_evidence']['nearest_preceding_heading']['body paragraph 4']['location'],'body paragraph 3')
        self.assertIn('Methods section',a[0]['response_text'])

    def test_unsupported_word_content_and_uncertainty(self):
        hidden='<w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t>Unpublished note.</w:t></w:r></w:p>'
        rich='<w:p><w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>2</w:t></w:r></w:p>'
        old=docx(self.tmp/'before.docx',hidden)
        new=docx(self.tmp/'after.docx',rich+p('Visible text.'))
        l=self.txt('letter.txt','Reviewer 1, Comment 1: Clarify.\nResponse: We revised the manuscript to read: “Visible text.”\nComment 2: Does the number occur?\nResponse: The revised manuscript now reads: “2”')
        a=self.check(l,new,'--main-before',old)
        self.assertEqual(a['omitted_blocks'],{'main_after':1,'main_before':1})
        self.assertEqual([i['checks'][0]['finding'] for i in a['items']],['located_before_incomplete','target_text_incomplete'])
        self.assertIn('clean text copy', self.check(old,new,ok=False))
        plain=self.txt('free.txt','We appreciate your feedback.')
        self.assertIn('no explicit', self.check(plain,new,ok=False))


    def test_word_table_headers_are_not_manuscript_sections_or_count_scopes(self):
        claim='The shutter closed first.'
        letter=self.txt('reply.txt','Reviewer 1\nComment 1: Report the order in Results.\nResponse: We revised the Results section of the manuscript to read: “'+claim+
            '”\nComment 2: Link Results to the count.\nResponse: The revised Results section refers readers to Table S1.')
        table=lambda x:'<w:tbl><w:tr><w:tc>'+x+'</w:tc></w:tr><w:tr><w:tc>'+p(claim)+'</w:tc></w:tr></w:tbl>'
        ptr=p('The events are listed in Table S1.')
        for header in (p('Results'),p('Readout').replace('<w:p>','<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr>')):
            ms=docx(self.tmp/'ms.docx',p('Methods')+table(header)+ptr+p('Results')+p('Observations are pending.'))
            a,b=self.check(letter,ms)['items']
            q,=a['checks'];self.assertEqual(q['locations'],{'main_after':['body paragraph 3']})
            self.assertEqual(q['section_evidence']['check'],'different_heading_check_location')
            self.assertEqual(q['section_evidence']['nearest_preceding_heading']['body paragraph 3'],
                             dict(text='Methods',location='body paragraph 1',recognized_section='methods'))
            self.assertEqual(b['statement_evidence'][0]['finding'],'inspect_scope_or_missing_source')
        # The ordinary table text still counts under a genuine Results section; a
        # misleading cell does not reset the next body paragraph's parent either.
        ms=docx(self.tmp/'ms.docx',p('Results')+table(p('Methods'))+ptr)
        a,b=self.check(letter,ms)['items']
        self.assertEqual(a['checks'][0]['section_evidence']['check'],'matching_heading')
        self.assertEqual(b['statement_evidence'][0]['finding'],'matching_source_token')
        ms=docx(self.tmp/'ms.docx',table(p('Results'))+ptr)
        a,b=self.check(letter,ms)['items']
        self.assertEqual(a['checks'][0]['section_evidence']['check'],'check_context')
        self.assertEqual(b['statement_evidence'][0]['finding'],'inspect_scope_or_missing_source')

    def test_title_in_bibliography_is_located_but_not_in_promised_results(self):
        sentence='Lined sockets suppressed rattle.'
        reply=self.txt('reply.txt','Reviewer 1\nComment 1: Locate the result.\nResponse: We revised the Results section of the manuscript to read: “'+sentence+'”')
        for heading in ('References','Bibliography:','## Works cited','7. Literature cited','参考文献'):
            with self.subTest(heading=heading):
                ms=self.txt('ms.txt','Results\nOnly rotation counts were recorded.\n'+heading+'\nFictional R1. '+sentence)
                z=self.check(reply,ms)['items'][0]['checks'][0]
                self.assertEqual(z['finding'],'located_no_before_copy')
                se=z['section_evidence'];self.assertEqual(se['check'],'different_heading_check_location')
                self.assertEqual(se['nearest_preceding_heading']['line 4'],dict(text=heading,location='line 3',recognized_section='references'))
        ms=docx(self.tmp/'ms.docx',p('Results')+p('Only rotation counts were recorded.')+p('References')+p('Fictional R1. '+sentence))
        z=self.check(reply,ms)['items'][0]['checks'][0]['section_evidence']
        self.assertEqual(z['nearest_preceding_heading']['body paragraph 4']['location'],'body paragraph 3')

    def test_requested_reference_addition_and_real_results_are_not_misreported(self):
        sentence='Lined sockets suppressed rattle.'
        reply=lambda sec:self.txt('reply.txt','Reviewer 1\nComment 1: Locate the edit.\nResponse: We revised the '+sec+' section of the manuscript to read: “'+sentence+'”')
        ms=self.txt('ms.txt','Results\nOnly rotation counts were recorded.\nReferences\nFictional R1. '+sentence)
        z=self.check(reply('References'),ms)['items'][0]['checks'][0]['section_evidence']
        self.assertEqual((z['named_in_reply'],z['check']),('references','matching_heading'))
        ms=self.txt('ms.txt','References\nFictional R1. An unrelated title.\nResults\nReferences to the rig are recorded separately.\n'+sentence)
        self.assertEqual(self.check(reply('Results'),ms)['items'][0]['checks'][0]['section_evidence']['check'],'matching_heading')
        ms=docx(self.tmp/'table.docx',p('Results')+'<w:tbl><w:tr><w:tc>'+p('References')+'</w:tc></w:tr></w:tbl>'+p(sentence))
        self.assertEqual(self.check(reply('Results'),ms)['items'][0]['checks'][0]['section_evidence']['check'],'matching_heading')

if __name__ == '__main__':
    unittest.main()
