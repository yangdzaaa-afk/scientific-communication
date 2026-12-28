import hashlib, json, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
from xml.etree import ElementTree as E
SCRIPT=Path(__file__).resolve().parents[1]/'scientific-communication'/'scripts'/'compare_measurements.py'
class Pairs(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.d=Path(self.t.name)
    def go(self,l,r,*args,word=False):
        a=self.d/'main.md';b=self.d/('si.docx' if word else 'si.txt');a.write_text(l)
        if word:
            W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}';doc=E.Element(W+'document');body=E.SubElement(doc,W+'body')
            for line in r.splitlines():
                if line=='[table]':E.SubElement(body,W+'tbl');continue
                p=E.SubElement(body,W+'p');E.SubElement(E.SubElement(p,W+'r'),W+'t').text=line
            with zipfile.ZipFile(b,'w') as z:z.writestr('word/document.xml',E.tostring(doc))
        else:b.write_text(r)
        sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();old=[sha(a),sha(b)]
        run=subprocess.run([sys.executable,'-B',str(SCRIPT),str(a),str(b),*args,'--json'],text=True,capture_output=True)
        self.assertEqual(old,[sha(a),sha(b)]);self.assertIn(run.returncode,(0,2),run.stderr);v=json.loads(run.stdout)
        self.assertEqual(old,[o['sha256'] for o in v['sources']]);self.assertEqual(run.returncode==0,v['status'] in ('selected_numbers_match','selected_descriptions_match'))
        return v
    def test_sentence_case_condition_cues_keep_the_unit_and_timepoint_distinct(self):
        args=('--cohort','active samples')
        self.assertEqual(self.go('At −24 °C, 58 active samples contributed.',
                                 'at −24 °C, 58 active samples contributed;',
                                 *args,word=True)['status'],'selected_numbers_match')
        for left,right in [('After 2 h','After 24 h'),('Before 2 h','After 2 h'),
                           ('Under 2 MPa','Under 2 mPa'),
                           ('After 6 h under 10 mPa','after 6 h under 90 mPa')]:
            with self.subTest(left=left,right=right):
                result=self.go(f'{left}, 7 active samples contributed.',
                               f'{right}, 7 active samples contributed.',*args,word=True)
                self.assertEqual(result['status'],'scope_needs_review')
                self.assertFalse(result['compared'])

    def test_identical_count_can_belong_to_distinct_written_symbol_conditions(self):
        args=('--cohort','ash specimens')
        stem='In the second batch, 3 ash specimens were loaded at '
        for a,b in [(stem+'0.1 Hz.',stem+'10.0 Hz.'),('Under 100 mPa, 3 ash specimens were retained.',
                                  'under 150 mPa, 3 ash specimens were retained.'),
                    (stem+'1 kHz.',stem+'1 Hz.')]:
            v=self.go(a,b,*args,word=True)
            self.assertEqual(v['status'],'scope_needs_review')
            self.assertFalse(v['compared'])
            self.assertEqual(v['literal_condition_difference']['written_count'],'3')
        for a,b in [(stem+'10.00 Hz.',stem+'10 Hz.'),
                    ('The instrument sampled at 20 Hz; 3 ash specimens were loaded.',
                     'The instrument sampled at 50 Hz; 3 ash specimens were loaded.'),
                    ('3 ash specimens were retained and the camera ran at 30 Hz.',
                     '3 ash specimens were retained and the camera ran at 60 Hz.')]:
            self.assertEqual(self.go(a,b,*args)['status'],'selected_numbers_match')

    def test_space_separated_compound_unit_cannot_match_its_prefix(self):
        for metric, compound, prefix in (
            ('dynamic viscosity','Pa s','Pa'),
            ('torque','N m','N'),
            ('thermal conductance','W K','W'),
        ):
            with self.subTest(compound=compound):
                left=f'For the new coating, {metric} was 4 {compound}.'
                right=f'For the new coating, {metric} was 4 {prefix}.'
                args=['--metric',metric,'--condition','new coating','--unit']
                v=self.go(left,right,*args,prefix)
                self.assertEqual(v['status'],'ambiguous_statement')
                self.assertFalse(v['compared'])
                self.assertEqual(self.go(left,left,*args,compound)['status'],'selected_numbers_match')
                self.assertEqual(self.go(right,right,*args,prefix)['status'],'selected_numbers_match')
        self.assertEqual(self.go('For the new coating, thickness was 4 mm after drying.',
                                 'For the new coating, thickness was 4 mm.',
                                 '--metric','thickness','--condition','new coating','--unit','mm')['status'],
                         'selected_numbers_match')
    def test_per_denominator_is_not_a_standalone_unit(self):
        args=('--metric','Loading','--condition','batch A','--unit')
        plain='For batch A, Loading was 2 mg.'
        for compound in ('mg per kg','mg per specimen','mg PER day'):
            normalized=f'For batch A, Loading was 2 {compound}.'
            with self.subTest(compound=compound):
                self.assertFalse(self.go(normalized,plain,*args,'mg')['compared'])
                self.assertEqual(self.go(normalized,normalized,*args,compound)['status'],'selected_numbers_match')
        # Ordinary trailing prose, including a separate attribution, is not a denominator.
        for extra in (' after drying',', per the operating protocol'):
            self.assertTrue(self.go(plain[:-1]+extra+'.',plain,*args,'mg')['compared'])
    def test_cohort_count_and_source(self):
        v=self.go('Two scans each. We used 13 hollow cores.','Title\nThere were 12 hollow cores.', '--cohort','hollow cores',word=True)
        self.assertEqual(v['status'],'reported_numbers_differ');self.assertEqual(v['sources'][1]['evidence'][0]['location'],'body paragraph 2')
    def test_count_not_average(self):
        v=self.go('We used hollow cores (n = 12).','There were 12 hollow cores.', '--cohort','hollow cores')
        self.assertEqual(v['status'],'selected_numbers_match')
    def test_approx_negative_range_denominator(self):
        for a in ['At least 12 hollow cores.','There were 3 of 12 hollow cores.','We did not use 12 hollow cores.','Results: 2–12 hollow cores.','1.12 hollow cores.']:
            with self.subTest(a=a):
                self.assertFalse(self.go(a,'There were 12 hollow cores.','--cohort','hollow cores')['compared'])
    def test_separate_population(self):
        v=self.go('Lot A had 12 hollow cores.','Lot B had 13 hollow cores.', '--cohort','hollow cores')
        self.assertEqual(v['status'],'scope_needs_review');self.assertFalse(v['compared'])
    def test_multiple_not_first(self):
        l='Trial: 3 hollow cores.\nRepeat: 5 hollow cores.';r='Reference: 3 hollow cores.'
        self.assertEqual(self.go(l,r,'--cohort','hollow cores')['status'],'ambiguous_selection')
        self.assertEqual(self.go(l,r,'--cohort','hollow cores','--left-at','Trial')['status'],'selected_numbers_match')
    def test_count_cannot_borrow_condition_or_location_across_contrast(self):
        left='The north bench accepted 18 distinct chime bars.'
        for join,n in ((', whereas ',18),(', while ',13),(', but ',13)):
            txt=f'The photo shows the north bench{join}the south bench accepted {n} distinct chime bars.'
            for flag in ('--condition','--right-at'):
                with self.subTest(join=join,flag=flag):
                    v=self.go(left,txt,'--cohort','distinct chime bars',flag,'north bench',word=True)
                    self.assertEqual(v['status'],'scope_across_contrast')
                    self.assertFalse(v['compared']);self.assertEqual(v['differences'],[])
                    row=v['sources'][1]['evidence'][0]
                    self.assertEqual((row['location'],row['context']),('body paragraph 1',txt))
                    a,b=row['contrast_evidence']
                    self.assertEqual((a['selected_phrases'],a['has_selected_count']),(['north bench'],False))
                    self.assertTrue(b['has_selected_count']);self.assertNotIn('has_selected_scalar',b)

    def test_count_on_selected_side_keeps_real_agreement_difference_and_ambiguity(self):
        args=['--cohort','distinct chime bars','--condition','free suspension']
        left='For free suspension, the retained distinct chime bars (n=18) were measured.'
        good='Whereas the cradle photo shows the mount, for free suspension we used 18 distinct chime bars.'
        self.assertEqual(self.go(left,good,*args)['status'],'selected_numbers_match')
        self.assertEqual(self.go(left,good.replace('18','17'),*args)['status'],'reported_numbers_differ')
        bad='Whereas the photo shows free suspension, the felt cradle used 18 distinct chime bars.'
        self.assertEqual(self.go(left,bad,*args)['status'],'scope_across_contrast')
        two='For free suspension we saw 7 distinct chime bars, whereas the other set held 11 distinct chime bars.'
        self.assertEqual(self.go(left,two,*args)['status'],'ambiguous_selection')
        # No separately selected condition/locator: preserve a narrow check of the printed count.
        self.assertEqual(self.go(left,good.replace('18','17'),'--cohort','distinct chime bars')['status'],'reported_numbers_differ')

    def test_band_uncertainty(self):
        v=self.go('The region in Figure 2b is a 90% prediction interval for a future core.',
        'Figure 2. (a) Response. (b) Bands are 95% confidence intervals for the mean width.', '--band','Figure 2b')
        self.assertEqual([d['field'] for d in v['differences']],['kind','level','estimand'])
    def test_parenthesized_mean_spread_reads_kind_and_written_multiplier(self):
        args=('--band','Figure 4a')
        one='Figure 4a shows diameter (mean ± SD).'
        def key(display):return f'Figure 4. (a) Diameter ({display}). (b) Other panel (mean ± SEM).'
        v=self.go(one,key('mean ± SEM'),*args,word=True)
        self.assertEqual(v['differences'],[{'field':'kind','left':'SD','right':'SEM'}])
        for matched in ('mean ± SD','mean ± 1.0 × SD','mean ± sample standard deviation'):
            self.assertEqual(self.go(one,key(matched),*args)['status'],'selected_descriptions_match')
        scale=self.go(one,key('mean ± 2 SD'),*args)
        self.assertEqual(scale['status'],'interval_descriptions_differ')
        self.assertEqual(scale['differences'],[{'field':'spread_multiplier','left':'1','right':'2'}])
        self.assertEqual(self.go('Figure 4a shows SD.',key('mean ± 2 SD'),*args)['status'],'interval_detail_not_stated')
        self.assertEqual(self.go(one,'Figure 4a: 95% CI for the mean diameter.',*args)['status'],'interval_descriptions_differ')

    def test_mean_spread_does_not_certify_unsupported_or_negated_formula(self):
        good='Figure 4a shows (mean ± SD).'
        for txt in ['Figure 4a does not show (mean ± SD).','Figure 4a shows (mean ± SD) / 2.',
                    'Figure 4a shows (mean ± 2 SD divided by n).','Figure 4a shows (mean ± 0 SD).',
                    'Figure 4a shows (mean ± -2 SD).','Figure 4a shows (mean ± 3/2 SD).',
                    'Figure 4a shows approximately (mean ± SD).','Figure 4a–b show (mean ± SD).',
                    'Figure 4a shows (mean ± SD) or (mean ± SEM).','Figure 4a shows 20 ± 2 mm.']:
            with self.subTest(txt=txt):
                self.assertFalse(self.go(good,txt,'--band','Figure 4a')['compared'])

    def test_no_main_supplement_collision(self):
        v=self.go('Figure 2b: 95% confidence interval.','Figure S2b: 95% confidence interval.','--band','Figure 2b')
        self.assertEqual(v['status'],'selection_not_found')
        w=self.go('Error bars in Fig. S2b show SD.','Figure S2. (a) Bars show SEM. (b) bars show SD.','--band','Figure S2b')
        self.assertEqual(w['status'],'selected_descriptions_match')
    def test_band_multi_negation(self):
        for s in ['Fig. 2b–d show SD.','Fig. 2b and c show SD.','Fig. 2b shows SD, not SEM.','Fig. 2b and Fig. 3c show SD.']:
            with self.subTest(s=s):self.assertFalse(self.go(s,'Figure 2b: SEM.','--band','Figure 2b')['compared'])
    def test_unspecified_band(self):
        self.assertFalse(self.go('Figure 2b shows the spread.','Figure 2b: SD.','--band','Figure 2b')['compared'])
    def test_scalar_requires_metric_binding(self):
        r='At low load the wedge width = 2.3 mm.';args=['--metric','wedge width','--condition','low load','--unit','mm']
        self.assertEqual(self.go('At low load the wedge width was 2.30 mm.',r,*args)['status'],'selected_numbers_match')
        self.assertFalse(self.go('At low load the wedge width was unavailable, but seam width was 2.3 mm.',r,*args)['compared'])
    def test_scalar_context(self):
        l='Dry pass: wedge width was 3 mm.';r='Wet pass: wedge width was 2 mm.';args=['--metric','wedge width','--unit','mm']
        self.assertEqual(self.go(l,r,*args)['status'],'condition_not_bound')
        self.assertEqual(self.go(l,r,*args,'--condition','Dry pass','--right-condition','Wet pass')['status'],'contexts_not_comparable')
        self.assertEqual(self.go(l,r,*args,'--condition','Dry pass')['sources'][1]['other_contexts_count'],1)
    def test_reference_potential(self):
        args=['--metric','onset potential','--unit','V','--condition','Wet']
        for a,b,why in [('0.22 V vs. RHE','0.22 V vs Ag/AgCl','reference_not_comparable'),('0.22 V vs RHE','220 mV vs RHE','units_not_comparable'),('0.22 V','0.22 V','reference_not_comparable'),('0.22 V vs Ag/AgCl (3 M KCl)','0.22 V vs Ag/AgCl (saturated KCl)','reference_not_comparable'),('0.22 V vs Ag/AgCl (3.1 M KCl)','0.22 V vs Ag/AgCl (3.9 M KCl)','reference_not_comparable')]:
            with self.subTest(a=a,b=b):self.assertEqual(self.go('Wet: onset potential = '+a+'.','Wet: onset potential = '+b+'.',*args)['status'],why)
        self.assertEqual(self.go('Wet: onset potential = −0.60 V vs. RHE.','Wet: onset potential = -0.6 V vs RHE.',*args)['status'],'selected_numbers_match')
    def test_unit_not_truncated(self):
        for s in ['3 mm/s','3 mm s⁻¹','3 mm²','3 mmHg','3.5–4 mm']:
            with self.subTest(s=s):self.assertFalse(self.go('Wet: thickness = '+s+'.','Wet: thickness = 3 mm.','--metric','thickness','--unit','mm','--condition','Wet')['compared'])
    def test_chinese_actual_source(self):
        self.assertEqual(self.go('复测包含16块独立板。','复测包含15块独立板。','--cohort','块独立板')['status'],'reported_numbers_differ')
        self.assertEqual(self.go('图2b显示90%预测区间。','图2b：图带为90%置信区间。','--band','图2b')['status'],'interval_descriptions_differ')
    def test_complex_docx(self):
        self.assertEqual(self.go('There were 2 cores.','[table]','--cohort','cores',word=True)['status'],'source_coverage_incomplete')
    def test_parenthetical_alias_and_missing_estimand(self):
        v=self.go('Fig. 3a shows a 90% confidence interval (CI) for the mean.','Figure 3a: 90% CI for the mean.', '--band','Fig. 3a')
        self.assertEqual(v['status'],'selected_descriptions_match')
        w=self.go('Fig. 3a shows a 90% confidence interval for the mean.','Figure 3a: 90% CI.', '--band','Fig. 3a')
        self.assertEqual(w['status'],'interval_detail_not_stated')
    def test_no_green_for_partial_and_unknown_reference(self):
        v=self.go('We had 3 shells.','[table]\nWe had 3 shells.','--cohort','shells',word=True)
        self.assertEqual(v['status'],'selected_fields_match_partial_coverage')
        w=self.go('Wet: onset potential was 0.2 V vs unknown.','Wet: onset potential was 0.2 V vs unknown.','--metric','onset potential','--condition','Wet','--unit','V')
        self.assertEqual(w['status'],'reference_not_comparable')
    def test_multiple_bounded_examples_but_total_preserved(self):
        v=self.go('\n'.join(['We had 2 shells.']*17),'We had 2 shells.','--cohort','shells')
        self.assertEqual(v['sources'][0]['evidence_count'],17);self.assertEqual(len(v['sources'][0]['evidence']),8)
        self.assertFalse(v['compared'])
    def test_missing_uncertainty_note_is_not_negation_of_a_measured_value(self):
        args=['--metric','groove span','--condition','glazed face','--unit','mm']
        note='no uncertainty estimate was reported';left=f'On the glazed face the groove span was 3.8 mm ({note}).'
        same='On the glazed face the groove span was 3.80 mm (uncertainty not supplied).'
        v=self.go(left,same,*args,word=True);self.assertEqual(v['status'],'selected_numbers_match')
        row=v['sources'][0]['evidence'][0];self.assertEqual(row['quote'],left);self.assertEqual(row['tokens'][0]['uncertainty_note'],note)
        diff=self.go(left,same.replace('3.80','8.3'),*args)
        self.assertEqual(diff['status'],'reported_numbers_differ');self.assertEqual(diff['differences'][0],dict(field='reported_scalar',left='3.8',right='8.3'))
        self.assertEqual(self.go(left,'On the glazed face the groove span was 3.8 mm.',*args)['status'],'selected_numbers_match')

    def test_uncertainty_exception_does_not_override_qualified_measurements(self):
        args=['--metric','groove span','--condition','glazed face','--unit','mm']
        ordinary='On the glazed face the groove span was 3.8 mm.'
        for v in [
            'On the glazed face the groove span was 3.8 mm (not a calibrated value).',
            'On the glazed face the groove span was 3.8 mm (uncertainty not reported for the target surface).',
            'Not on the glazed face: groove span was 3.8 mm (no uncertainty estimate was reported).',
            'On the glazed face the groove span was 3.8 mm or 4.2 mm (no uncertainty estimate was reported).',
            'On the glazed face the groove span was <3.8 mm (no uncertainty estimate was reported).',
            'On the glazed face groove span was 3.8 mm/s (no uncertainty estimate was reported).',
        ]:
            with self.subTest(v=v):self.assertFalse(self.go(v,ordinary,*args)['compared'])
        for metric in ('uncertainty estimate','standard error','confidence interval width'):
            x=f'On the glazed face the {metric} was 3.8 mm (no uncertainty estimate was reported).'
            self.assertFalse(self.go(x,x,'--metric',metric,'--condition','glazed face','--unit','mm')['compared'])

    def test_uncertainty_note_is_not_a_condition_or_location_selector(self):
        q='On the glazed face the groove span was 3.8 mm (no uncertainty estimate was reported).'
        for filters in [('--condition','uncertainty estimate'),('--condition','glazed face','--left-at','was reported')]:
            with self.subTest(filters=filters):self.assertFalse(self.go(q,q,'--metric','groove span','--unit','mm',*filters)['compared'])

    def test_scalar_cannot_borrow_condition_from_opposite_contrast_arm(self):
        args=['--metric','drying lag','--condition','notched tray','--unit','min']
        claim='On the notched tray, drying lag was 9 min.'
        for join in (', whereas ', ', while ', ', but '):
            src='On the notched tray only final mass was recorded'+join+'on the smooth tray drying lag was 9 min.'
            with self.subTest(join=join):
                v=self.go(claim,src,*args,word=True);self.assertEqual(v['status'],'scope_across_contrast')
                self.assertFalse(v['compared']);self.assertEqual(v['differences'],[])
                hit=v['sources'][1]['evidence'][0];self.assertEqual((hit['location'],hit['context']),('body paragraph 1',src))
                a,b=hit['contrast_evidence'];self.assertEqual((a['selected_phrases'],a['has_selected_scalar']),(['notched tray'],False))
                self.assertEqual((b['selected_phrases'],b['has_selected_scalar']),([],True))
        v=self.go(claim,'On the smooth tray drying lag was 11 min, whereas the notched tray was weighed.',*args)
        self.assertEqual(v['status'],'scope_across_contrast');self.assertEqual(v['differences'],[])

    def test_leading_contrast_uses_separator_not_initial_word(self):
        args=['--metric','drying lag','--condition','notched tray','--unit','min']
        claim='On the notched tray, drying lag was 9 min.'
        bad='Whereas the notched tray was weighed, on the smooth tray drying lag was 9 min.'
        good='Whereas the smooth tray was weighed, on the notched tray drying lag was 9 min.'
        self.assertEqual(self.go(claim,bad,*args)['status'],'scope_across_contrast')
        self.assertEqual(self.go(claim,good,*args)['status'],'selected_numbers_match')
        complex_form='Whereas the notched tray, after weighing, was archived, on the smooth tray drying lag was 9 min.'
        v=self.go(claim,complex_form,*args);self.assertFalse(v['compared'])
        self.assertIn('boundary',v['sources'][1]['evidence'][0]['contrast_evidence'][0]['note'])

    def test_scalar_same_contrast_arm_retains_compare_and_existing_ambiguity(self):
        args=['--metric','drying lag','--condition','notched tray','--unit','min']
        claim='On the notched tray, drying lag was 9 min.'
        self.assertEqual(self.go(claim,'The smooth tray was weighed, whereas on the notched tray drying lag was 9.0 min.',*args)['status'],'selected_numbers_match')
        self.assertEqual(self.go(claim,'On the notched tray drying lag was 10 min, while the smooth tray was weighed.',*args)['status'],'reported_numbers_differ')
        two='On the notched tray drying lag was 9 min, whereas on the smooth tray drying lag was 9 min.'
        self.assertEqual(self.go(claim,two,*args)['status'],'ambiguous_selection')
        qualified='On the notched tray drying lag was 9 min, but this is not a calibrated result.'
        self.assertEqual(self.go(claim,qualified,*args)['status'],'ambiguous_statement')

    def test_scalar_literal_locator_cannot_borrow_other_contrast_arm(self):
        claim='On the notched tray, drying lag was 9 min.'
        src='On the notched tray drying lag was 9 min, whereas the archive copy lists masses.'
        v=self.go(claim,src,'--metric','drying lag','--condition','notched tray','--unit','min','--right-at','archive copy')
        self.assertEqual(v['status'],'scope_across_contrast')
        self.assertFalse(v['compared']);self.assertEqual(v['sources'][1]['evidence'][0]['contrast_evidence'][1]['selected_phrases'],['archive copy'])

    def test_chinese_contrast_is_not_condition_inheritance(self):
        args=['--metric','恢复时间','--condition','单面照明','--unit','s']
        claim='单面照明下恢复时间为14 s。'
        for join in ('，而','，但','，但是'):
            v=self.go(claim,'单面照明下测量了亮度'+join+'在双面照明下恢复时间为14 s。',*args)
            self.assertEqual(v['status'],'scope_across_contrast')
        self.assertEqual(self.go(claim,'在双面照明下记录亮度，而在单面照明下恢复时间为14.0 s。',*args)['status'],'selected_numbers_match')

    def test_percentage_keeps_adjacent_count_basis_attached_to_selected_result(self):
        args=['--metric','capture rate','--unit','%','--condition','return lane']
        def result(v):return f'On the return lane, capture rate was {v}.'
        a=result('75% (3 of 4 tickets)')
        for q in ['75% (6 of 8 tickets)','74% (17 of 23 tickets)','75% (3 of 4 passes)','75% (3 of 4)']:
            with self.subTest(q=q):
                r=self.go(a,'Figure 1. '+result(q),*args,word=True)
                self.assertEqual(r['status'],'count_basis_needs_review')
                self.assertFalse(r['compared']);self.assertFalse(r['differences'])
                row=r['sources'][1]['evidence'][0];self.assertEqual(row['location'],'body paragraph 1')
                self.assertIn(row['tokens'][0]['count_basis']['token'],row['quote'])
        for q in ['75% (003 out of 004 tickets)','75.0%（3 of 4 tickets）']:
            self.assertEqual(self.go(a,result(q),*args)['status'],'selected_numbers_match')
        # Same denominator, different reported numerators, despite valid identical integer rounding.
        b=result('75% (749 of 1000 tickets)')
        v=self.go(b,result('75% (751 of 1000 tickets)'),*args)
        self.assertTrue(v['compared']);self.assertEqual(v['status'],'reported_numbers_differ')
        self.assertEqual(v['differences'],[dict(field='reported_numerator',left='749',right='751')])
        v=self.go(a,result('50% (2 of 4 tickets)'),*args)
        self.assertEqual({x['field'] for x in v['differences']},{'reported_numerator','reported_scalar'})

    def test_percentage_basis_is_not_inferred_from_unattached_counts_or_other_metric(self):
        args=['--metric','capture rate','--unit','%','--condition','return lane']
        a='On the return lane, capture rate was 75% (3 of 4 tickets).'
        for q in ['On the return lane, capture rate was 75%.','On the return lane, capture rate was 75%. Recheck: (3 of 4 tickets).',
                  'On the return lane, capture rate was 75% and return rate was 80% (4 of 5 tickets).',
                  'On the return lane, capture rate was 75% (3/4).']:
            v=self.go(a,q,*args)
            self.assertEqual(v['status'],'count_basis_not_bound');self.assertFalse(v['compared'])
        plain='On the return lane, capture rate was 75%.'
        self.assertEqual(self.go(plain,plain,*args)['status'],'selected_numbers_match')
        for malformed in ['3 of 0 tickets','5 of 4 tickets','3 of 4.5 tickets','3 of 4 tickets, estimated','3 of several tickets']:
            with self.subTest(malformed=malformed):
                q=f'On the return lane, capture rate was 75% ({malformed}).'
                self.assertFalse(self.go(q,q,*args)['compared'])
        for q in ['75% (3 of 4 tickets) / 2','75% (3 of 4 tickets) - 25%',
                  '75% (3 of 4 tickets) (6 of 8 tickets)','75% （3 of 4 tickets)']:
            self.assertFalse(self.go(a,'On the return lane, capture rate was '+q+'.',*args)['compared'])
        other='On the return lane the photographs were archived, whereas on the supply lane capture rate was 75% (3 of 4 tickets).'
        self.assertEqual(self.go(a,other,*args)['status'],'scope_across_contrast')

class SourceCells(unittest.TestCase):
    field='crease depth [mm]'
    lhs='strip,press,crease depth [mm]\n07,single,0.18\n07,double,0.46\n08,single,0.32\n08,double,0.32\n'
    chart='press,crease depth [mm],strip\ndouble,0.18,07\nsingle,0.46,07\ndouble,0.32,08\nsingle,0.32,08\n'
    selection=['--cell',field,'--where','strip','07','--where','press','double']
    def runpair(self,right=None,*,left=None,args=None,parse=True):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'acq.csv',Path(d)/'export.csv'
            a.write_bytes((self.lhs if left is None else left).encode());b.write_bytes((self.chart if right is None else right).encode())
            orig=[p.read_bytes() for p in (a,b)]
            q=subprocess.run([sys.executable,'-B',str(SCRIPT),str(a),str(b),*(self.selection if args is None else args),'--json'],text=True,capture_output=True)
            self.assertEqual(orig,[p.read_bytes() for p in (a,b)])
            if not parse:
                self.assertEqual(q.returncode,2);self.assertFalse(q.stdout);return q.stderr
            v=json.loads(q.stdout)
            self.assertEqual([hashlib.sha256(b).hexdigest() for b in orig],[i['sha256'] for i in v['sources']])
            self.assertEqual(q.returncode,0 if v['status']=='selected_cells_match' else 2)
            return v
    def test_misbound_condition_despite_identical_aggregate(self):
        v=self.runpair();self.assertEqual(v['status'],'selected_cells_differ')
        self.assertEqual(v['differences'],[dict(field='selected_cell',left='0.46',right='0.18')])
        a,b=v['sources'];self.assertEqual([x['evidence'][0]['location'] for x in (a,b)],
            ['CSV record 3 (ends on line 3), column 3','CSV record 2 (ends on line 2), column 2'])
        self.assertEqual(v['selection']['where'],{'strip':'07','press':'double'})
    def test_reorder_distinct_from_swap_and_equal_other_rows_not_a_find(self):
        correct=self.chart.replace('double,0.18,07','double,4.60E-1,07').replace('single,0.46,07','single,0.18,07')
        self.assertEqual(self.runpair(correct)['status'],'selected_cells_match')
        self.assertEqual(self.runpair(args=['--cell',self.field,'--where','strip','08','--where','press','double'])['status'],'selected_cells_match')
    def test_absent_duplicate_and_underspecified_key_do_not_compare(self):
        for right,args,counts in [
            (self.chart.replace('double,0.18,07','double,0.46,7'),self.selection,[1,0]),
            (self.chart+'double,0.18,07\n',self.selection,[1,2]),
            (self.chart,['--cell',self.field,'--where','strip','07'],[2,2])]:
            v=self.runpair(right,args=args);self.assertEqual(v['status'],'row_not_unique_or_absent')
            self.assertFalse(v['compared']);self.assertEqual(counts,[x['evidence_count'] for x in v['sources']])
    def test_header_unit_and_structural_identity_must_be_bound(self):
        for h in ['crease depth [cm]','crease depth [mm],crease depth [mm]','other quantity [mm]']:
            v=self.runpair(self.chart.replace(self.field,h));self.assertEqual(v['status'],'column_not_bound');self.assertFalse(v['compared'])
    def test_unmeasured_censored_and_nonnumeric_are_not_zero(self):
        for v in ('','NA','<0.18','±0.18','0.18 mm','NaN'):
            q=self.runpair(self.chart.replace('double,0.18,07','double,'+v+',07'))
            self.assertFalse(q['compared']);self.assertEqual(q['status'],'cell_not_numeric')
    def test_bom_quoted_key_and_multiline_location(self):
        a='\ufeffstrip,press,crease depth [mm]\r\n"07,\nblue",double,−0.125\r\n'
        b='crease depth [mm],strip,press\n-1.25E-1,"07,\nblue",double\n'
        v=self.runpair(b,left=a,args=['--cell',self.field,'--where','strip','07,\nblue','--where','press','double'])
        self.assertEqual(v['status'],'selected_cells_match');self.assertIn('ends on line 3',v['sources'][0]['evidence'][0]['location'])
    def test_reject_malformed_rows_and_mixed_selector_modes(self):
        self.assertIn('expected 3',self.runpair(self.chart+'extra,row\n',parse=False))
        for args in [self.selection+['--unit','mm'],self.selection+['--where','strip','07'],['--cell','depth','--where','strip','07'],['--cell',self.field],['--metric','x','--unit','mm','--where','strip','07']]:
            self.assertTrue(self.runpair(args=args,parse=False))

if __name__=='__main__':unittest.main()
