import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

SCRIPT=Path(__file__).resolve().parents[1]/'scientific-communication/scripts/plan_storyline.py'
HEAD='# Cycles before and after conditioning\n\n## 摘要\n\n在采样条件下，两个信号的变化方向不同。\n\n'
BODY='## Results\n\nConditioning reduced the lag from 12 to 8 s (Fig. 2).\nThe comparison was at 4 °C.\n\nAt 30 °C, the medians were indistinguishable (Table S3).\n\nThis difference does not identify a mechanism.\n\n## Discussion\n\nA longer observation period may matter.\n'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
def docx(path,inner):
    with ZipFile(path,'w') as z:z.writestr('word/document.xml','<w:document xmlns:w="'+W+'"><w:body>'+inner+'</w:body></w:document>')
def wp(s):return '<w:p><w:r><w:t>'+s+'</w:t></w:r></w:p>'
class StoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.p=self.root/'draft.md';self.p.write_text(HEAD+BODY,encoding='utf8');self.n=self.root/'notes.txt';self.n.write_text('No separate replicates at 40 °C.',encoding='utf8')
    def runcli(self,*args,bad=False,file=None):
        r=subprocess.run([sys.executable,'-B',str(SCRIPT),str(file or self.p),*map(str,args),'--json'],capture_output=True,text=True)
        if bad:self.assertEqual(r.returncode,2,(r.stdout,r.stderr));self.assertFalse(r.stdout);return r.stderr
        self.assertEqual(r.returncode,0,r.stderr);return json.loads(r.stdout)
    def inventory(self):return self.runcli('--notes',self.n)['inventory']
    def test_supplement_is_evidence_not_an_author_note_or_manuscript_move(self):
        si=self.root/'support.md';si.write_text('## Timing\n\nAn exposure was missing.',encoding='utf8')
        args=('--notes',self.n,'--si',si)
        report=self.runcli(*args)
        self.assertEqual([(f['source'],f['role']) for f in report['sources']],
                         [('M','manuscript'),('N1.','author_note'),('S1.','supporting_information')])
        point=report['inventory'][-1];self.assertEqual((point['source'],point['location']),('S1.','line 3'))
        beat=self.runcli(*args,'--question','Coverage?','--quote','Actual record',point['id'],'An exposure was missing.')['reader_path'][0]
        self.assertEqual(beat['selected_quote']['literal'],beat['text'])
        self.assertIn('only contiguous manuscript prose',self.runcli(*args,'--question','Mix?','--order',
                      report['inventory'][4]['id']+','+point['id'],bad=True))
        self.assertIn('same physical source',self.runcli('--notes',si,'--si',si,bad=True))
        si.write_text('## Timing\n\nA different exposure was missing.',encoding='utf8')
        self.assertIn('stale',self.runcli(*args,'--question','Coverage?','--beat','Record',point['id'],bad=True))

    def test_reverse_outline_excerpts_and_locations(self):
        m=self.inventory();p=next(p for p in m if 'Conditioning reduced' in p['excerpt']);self.assertEqual(p['location'],'lines 9–10');self.assertEqual(p['section'],'Results');self.assertEqual(p['figure_mentions'],['Fig. 2']);self.assertEqual(m[-1]['source'],'N1.');self.assertEqual(m[-1]['section'],'[unclassified]')
    def test_paging_search_and_no_implicit_cropping(self):
        self.p.write_text('## Results\n\n'+'\n\n'.join(f'Batch {i}: inspection.' for i in range(51)))
        total=self.runcli();self.assertEqual(total['window'],{'matched':52,'offset':0,'shown':40,'next_offset':40});r=self.runcli('--offset','40');self.assertEqual(r['window']['shown'],12);self.assertIsNone(r['window']['next_offset']);r=self.runcli('--section','results','--find','Batch 17');self.assertEqual(r['window']['shown'],1);self.assertEqual(r['inventory'][0]['excerpt'],'Batch 17: inspection.');self.assertEqual(self.runcli('--section','not present')['window']['matched'],0);self.runcli('--limit',0,bad=True)
    def test_path_selected_roles_are_not_automatically_inferred(self):
        m=self.inventory();a=m[4];n=m[-1];r=self.runcli('--notes',self.n,'--question','What was not tested?','--beat','material boundary',n['id'],'--beat','comparison',a['id']);self.assertEqual([p['id'] for p in r['reader_path']],[n['id'],a['id']]);self.assertEqual(r['reader_path'][1]['text'],'Conditioning reduced the lag from 12 to 8 s (Fig. 2).\nThe comparison was at 4 °C.');self.assertEqual(r['inventory'],[])
    def test_mixed_paragraph_selects_two_roles_without_losing_context(self):
        m=self.inventory();p=m[4];s='The comparison was at 4 °C.';r=self.runcli('--question','scope?','--quote','condition',p['id'],s,'--beat','context',m[5]['id'],'--quote','observation',p['id'],'from 12 to 8 s');x=r['reader_path'];self.assertEqual([a['proposed_role'] for a in x],['condition','context','observation']);self.assertEqual(x[0]['text'],x[2]['text']);q=x[0]['selected_quote'];self.assertEqual(x[0]['text'][q['start_char']:q['end_char_exclusive']],s)
    def test_bad_repeated_or_partial_number_quote_rejected(self):
        self.p.write_text('At −5 s, A gave 12.4. A gave 12.4.');p=self.runcli()['inventory'][0]
        for q in ['5 s','2.4','A gave 12.4','unmeasured','']:
            with self.subTest(q=q):self.runcli('--question','scope','--quote','observation',p['id'],q,bad=True)
    def test_order_changes_only_order(self):
        ps=self.inventory()[4:7];ids=[ps[i]['id'] for i in [1,0,2]];old=self.p.read_bytes();r=self.runcli('--question','reader first sees the null','--order',','.join(ids))['order_preview'];self.assertTrue(r['changed']);self.assertEqual([p['id'] for p in r['proposed_order']],ids);self.assertEqual(r['original_order'],[p['id'] for p in ps]);self.assertTrue(r['reread_after_move']);self.assertEqual(self.p.read_bytes(),old)
        for p in r['proposed_order']:self.assertEqual(hashlib.sha256(p['text'].encode()).hexdigest(),p['sha256_text'])
    def test_first_mention_order_preserves_prior_context_and_nonconsecutive_repeats(self):
        self.p.write_text('## Introduction\n\nPrevious map (Fig. 3).\n\n## Results\n\nFrame (Fig. 1).\n\nEvidence (Fig. 2), with context (Fig. 3).\n');m=self.inventory();r=self.runcli('--question','Compare','--order',m[4]['id']+','+m[3]['id'])['order_preview']['literal_figure_table_order'];self.assertEqual(r,{'before':['Fig. 3','Fig. 1','Fig. 2'],'after':['Fig. 3','Fig. 2','Fig. 1'],'changed':True})
    def test_no_change_is_an_explicit_valid_outcome(self):
        ps=self.inventory()[4:6];r=self.runcli('--question','current order','--order',','.join(q['id'] for q in ps));self.assertFalse(r['order_preview']['changed']);self.assertIn('order is unchanged',r['order_preview']['boundary'])
        plain=subprocess.check_output([sys.executable,'-B',str(SCRIPT),str(self.p),'--question','retain','--order',','.join(q['id'] for q in ps)],text=True);self.assertIn('Original order retained',plain);self.assertIn('First-mention order unchanged: Fig. 2, Table S3',plain)
    def test_reject_missing_middle_duplicate_and_cross_section(self):
        m=self.inventory()
        for ids in [(4,6),(4,4),(6,8),(3,4)]:
            with self.subTest(ids=ids):self.runcli('--question','x','--order',','.join(m[i]['id'] for i in ids),bad=True)
    def test_stale_source_even_if_selected_sentence_unchanged(self):
        key=self.inventory()[4]['id'];self.p.write_text(HEAD+BODY+'\nAnother point.',encoding='utf8');self.assertIn('stale',self.runcli('--question','x','--beat','result',key,bad=True))
    def test_fence_blocks_do_not_become_evidence(self):
        self.p.write_text('## Findings\n\nFirst paragraph.\n\n```\nFigure 999.\n```\n\nAnother paragraph.\n')
        r=self.runcli();m=r['inventory'];self.assertEqual(len(m),3);self.assertEqual(r['omitted'][0]['omitted'],'fenced content');self.runcli('--question','x','--order',m[2]['id']+','+m[1]['id'],bad=True)
    def test_note_cannot_be_inserted_into_manuscript_order(self):
        a,*_,n=self.inventory();self.runcli('--notes',self.n,'--question','x','--order',n['id']+','+a['id'],bad=True)
    def test_literal_scope_not_claim_for_head_tail(self):
        self.p.write_text('a'*160+'not estimated'+'b'*170,encoding='utf8');m=self.runcli()['inventory'][0];self.assertNotIn('not estimated',m['excerpt']);self.assertIn('not estimated',self.runcli('--full')['inventory'][0]['text'])
    def test_docx_ordinary_paragraph_styles_omissions(self):
        d=self.root/'paper.docx';docx(d,'<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Stored heat</w:t></w:r></w:p>'+wp('Observed 37 °C.')+'<w:tbl><w:tr><w:tc>'+wp('DO NOT QUOTE')+'</w:tc></w:tr></w:tbl>'+'<w:p><w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>2</w:t></w:r></w:p>'+wp('The reading later fell.'));r=self.runcli(file=d);self.assertEqual(len(r['inventory']),3);self.assertEqual(len(r['omitted']),2);self.assertEqual(r['inventory'][-1]['section'],'Stored heat');self.assertEqual(r['inventory'][-1]['location'],'body paragraph 4');self.assertNotIn('DO NOT QUOTE',json.dumps(r))
    def test_no_miscellaneous_input_or_silent_precision_changes(self):
        self.runcli('--notes',self.p,bad=True);self.runcli('--beat','result',self.inventory()[4]['id'],bad=True)
        self.p.write_text('检测值 −0.60 V，未校正。',encoding='utf8');self.assertEqual(self.runcli('--full')['inventory'][0]['text'],'检测值 −0.60 V，未校正。')

    def test_control_interpretation_outside_reorder_shows_both_neighbors(self):
        tilted='The spot shifted 6 mm when the mount was tilted (Fig. 2a).'
        control='With the mount clamped, restarting the motor produced no discernible spot displacement (Fig. 2b).'
        claim='This result limits the restart explanation; it does not establish what caused the shift.'
        self.p.write_text('\n\n'.join(['## Results',tilted,control,claim]))
        old=self.p.read_bytes(); _,a,b,c=self.runcli()['inventory']
        args=['--question','What does the clamped-mount control establish?','--order',b['id']+','+a['id']]
        checks=self.runcli(*args)['order_preview']['reread_after_move']
        self.assertEqual(len(checks),1); x=checks[0]
        self.assertEqual((x['id'],x['literal'],x['outside_order_span'],x['neighbor_direction'],x['excerpt']),
                         (c['id'],'This result',True,'previous',claim))
        self.assertEqual((x['before']['id'],x['before']['excerpt']),(b['id'],control))
        self.assertEqual((x['after']['id'],x['after']['excerpt']),(a['id'],tilted))
        report=subprocess.check_output([sys.executable,'-B',str(SCRIPT),str(self.p),*args],text=True)
        for value in ('outside the reordered span',control,tilted,claim,'only a reader can judge'):
            self.assertIn(value,report)
        self.assertEqual(self.p.read_bytes(),old)

    def test_forward_context_outside_span_and_unchanged_forward_reference(self):
        self.p.write_text('## Results\n\n如下所示，先辨认空白盘所用的条件。\n\n空白盘保持静置。\n\n倾斜盘上出现位移。')
        _,lead,a,b=self.runcli()['inventory']
        def ctx(order):
            return self.runcli('--question','先读哪一项？','--order',','.join(p['id'] for p in order))['order_preview']['reread_after_move']
        self.assertEqual(ctx([a,b]),[])
        check,=ctx([b,a])
        self.assertEqual((check['id'],check['literal'],check['outside_order_span'],check['neighbor_direction']),
                         (lead['id'],'如下所示',True,'next'))
        self.assertEqual((check['before']['id'],check['after']['id']),(a['id'],b['id']))
        self.assertEqual(ctx([b,lead,a]),[])  # lead and its next passage travel together

    def test_backward_context_noop_unchanged_pair_and_barriers(self):
        self.p.write_text('## Results\n\nThe frame was tilted.\n\nA blank disk remained still.\n\nThis result concerns the blank only.')
        _,a,b,c=self.runcli()['inventory']
        def ctx(order):
            return self.runcli('--question','What was controlled?','--order',','.join(p['id'] for p in order))['order_preview']['reread_after_move']
        self.assertEqual(ctx([a,b,c]),[])
        self.assertEqual(ctx([b,c,a]),[])  # phrase keeps its own previous passage
        for barrier in ['## Separate task','| arm | displacement |']:
            self.p.write_text(f'## Results\n\nTilt.\n\nClamp.\n\n{barrier}\n\nThis result concerns another comparison.')
            m=self.runcli()['inventory']
            self.assertEqual(ctx([m[2],m[1]]),[])

    def test_directional_context_handles_readable_boundary_and_repeated_cue(self):
        self.p.write_text('## Results\n\nThis result has limits. This result refers to one mount.\n\nThe frame was tilted.')
        _,a,b=self.runcli()['inventory']
        checks=self.runcli('--question','Which mount?','--order',b['id']+','+a['id'])['order_preview']['reread_after_move']
        self.assertEqual(len(checks),1);self.assertFalse(checks[0]['outside_order_span'])
        self.assertIsNone(checks[0]['before']);self.assertEqual(checks[0]['after']['id'],b['id'])

    def test_crossed_questions_with_missing_reverse_links(self):
        self.p.write_text('冷却能缩短延迟吗？能延长寿命吗？\n\n记录启动延迟，跟踪循环次数。延迟减少三秒（图1）。可能源于热漂移。冷却缩短延迟并延长寿命。', encoding='utf8')
        old = self.p.read_bytes()
        a,b = [p['id'] for p in self.runcli()['inventory']]
        args = ['--chains','--question','冷却的两项承诺是否成立？']
        for role, point, phrase in [
                ('甲:question',a,'冷却能缩短延迟吗？'), ('乙:question',a,'能延长寿命吗？'),
                ('甲:method',b,'记录启动延迟'), ('乙:method',b,'跟踪循环次数'),
                ('甲:result',b,'延迟减少三秒'), ('甲:interpretation',b,'可能源于热漂移'),
                ('甲:conclusion',b,'冷却缩短延迟'), ('乙:conclusion',b,'延长寿命。')]:
            args.extend(['--quote',role,point,phrase])
        report = self.runcli(*args)
        self.assertEqual(report['overlapping_path_numbers'],[])
        self.assertIsNone(report['chains']['甲']['first_unbound'])
        second = report['chains']['乙']
        self.assertEqual(second['first_unbound'],'result')
        self.assertEqual(second['first_unbound_from_conclusion'],'interpretation')
        self.assertEqual(second['path_numbers'],dict(question=[2],method=[4],result=[],interpretation=[],conclusion=[8]))
        self.assertEqual(report['reader_path'][7]['location'],'line 3')
        plain = subprocess.check_output([sys.executable,'-B',str(SCRIPT),str(self.p),*args],text=True)
        self.assertIn('乙: question 2 → method 4 → result — → interpretation — → conclusion 8',plain)
        self.assertEqual(self.p.read_bytes(),old)
        self.p.write_bytes(old+b'\n')
        self.assertIn('stale',self.runcli(*args,bad=True))

    def test_shared_spans_and_separate_si_not_notes(self):
        si = self.root/'support.txt'
        si.write_text('The warm trial had a missing sample.')
        args = ['--notes',self.n,'--si',si]
        m = self.runcli(*args)['inventory']
        args += ['--chains','--question','Does the effect persist?',
                 '--beat','A:result',m[4]['id'],'--beat','A:result',m[-1]['id'],
                 '--quote','B:method',m[4]['id'],'at 4 °C.']
        r = self.runcli(*args)
        self.assertEqual(r['overlapping_path_numbers'],[[1,3]])
        self.assertEqual(r['chains']['A']['path_numbers']['result'],[1,2])
        self.assertEqual(r['chains']['B']['first_unbound'],'question')
        self.assertEqual(r['reader_path'][1]['source'],'S1.')
        for role, point in [(' :result',4),('A\u200b:result',4),('A:results',4),('A:result',4),
                            ('A:method',3),('A:method',-2)]:
            with self.subTest(role=role,point=point):
                self.runcli(*args,'--beat',role,m[point]['id'],bad=True)
        self.runcli('--chains',bad=True)
        self.runcli(*args,'--question','\u200b',bad=True)
        self.runcli(*args,'--order',m[4]['id']+','+m[5]['id'],bad=True)

if __name__=='__main__':unittest.main()
