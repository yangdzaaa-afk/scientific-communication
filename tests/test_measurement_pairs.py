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
    def test_band_uncertainty(self):
        v=self.go('The region in Figure 2b is a 90% prediction interval for a future core.',
        'Figure 2. (a) Response. (b) Bands are 95% confidence intervals for the mean width.', '--band','Figure 2b')
        self.assertEqual([d['field'] for d in v['differences']],['kind','level','estimand'])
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
if __name__=='__main__':unittest.main()
