import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scientific-communication' / 'scripts' / 'check_communication.py'
spec = importlib.util.spec_from_file_location('checker', SCRIPT)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


def make():
    return dict(schema_version=1, mode='design', reader_question='Which two quantities were measured?', audience='researcher',
                constraints=['preserve source appearance'], sources=[dict(id='S1',location='synthetic confirmed table row A',status='verified')],
                claims=[dict(id='g',subject='A',metric='yield',value='82.0',unit='%',conditions={'potential':'−0.60 V vs RHE'},strength='observed',evidence_ids=['S1'],scope='sampled condition'),
                        dict(id='f',subject='A',metric='FE',value='46.00',unit='%',conditions={'potential':'−0.60 V vs RHE'},strength='observed',evidence_ids=['S1'],scope='sampled condition')],
                representations=[dict(id='p',medium='figure',claim_ids=['g','f'],purpose='distinct comparison',priority='primary',evidence_location='panel A',editability='native marks requested')])

class ContractTest(unittest.TestCase):
    def test_cli_unicode_report_with_legacy_stdout(self):
        before = make()
        changed = copy.deepcopy(before)
        changed["claims"][0]["conditions"] = {"电流": "0.2 A g⁻¹", "备注": "复测"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for filename, record in (("before.json", before), ("after.json", changed)):
                (root / filename).write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
            for encoding in ("utf-8", "gbk", "cp1252"):
                with self.subTest(encoding=encoding):
                    proc = subprocess.run(
                        [sys.executable, str(SCRIPT), "compare", "before.json", "after.json"],
                        cwd=root, capture_output=True,
                        env={**os.environ, "PYTHONIOENCODING": encoding},
                    )
                    self.assertEqual(proc.returncode, 2, proc.stderr)
                    self.assertFalse(proc.stderr)
                    report = json.loads(proc.stdout.decode("utf-8"))
                    self.assertEqual(report["status"], "review_required")
                    self.assertEqual(report["changes"][0]["after"], changed["claims"][0]["conditions"])
                    if encoding == "utf-8":
                        self.assertIn("复测".encode("utf-8"), proc.stdout)
                    else:
                        self.assertTrue(proc.stdout.isascii())

    def test_direct_condition_entry_requires_explicit_text_or_setting(self):
        record = make()
        for value, expected in (("", "invalid_record"), ("  ", "invalid_record"),
                                ("not reported", "structurally_valid"), (0, "structurally_valid"),
                                (False, "structurally_valid")):
            with self.subTest(value=value):
                record["claims"][0]["conditions"] = {"surface": value, "window": "K"}
                self.assertEqual(c.report(record)["status"], expected)

    def test_json_boolean_condition_is_not_a_numeric_setting(self):
        before = make()
        for old, new, changed in ((False, 0, True), (1, True, True),
                                  ({"sequence": [True, 0]}, {"sequence": [1, False]}, True),
                                  ({"reference": False, "lag": 0}, {"lag": 0.0, "reference": False}, False)):
            with self.subTest(old=old, new=new):
                before["claims"][0]["conditions"] = {"acquisition": old}
                after = copy.deepcopy(before)
                after["claims"][0]["conditions"]["acquisition"] = new
                result = c.compare(before, after)
                self.assertEqual(result["status"], "review_required" if changed else "no_protected_differences")
                self.assertEqual([x["field"] for x in result["changes"]], ["conditions"] if changed else [])

    def test_identity_not_list_order(self):
        old=make(); new=copy.deepcopy(old);new['claims'].reverse()
        new['claims'][0]['value']=46
        self.assertEqual(c.compare(old,new)['status'],'no_protected_differences')

    def test_identical_value_set_swapped_association(self):
        old=make();new=copy.deepcopy(old)
        new['claims'][0]['value'],new['claims'][1]['value']=new['claims'][1]['value'],new['claims'][0]['value']
        result=c.compare(old,new)
        self.assertEqual(result['status'],'review_required')
        self.assertEqual({x['claim_id'] for x in result['changes'] if x['field']=='value'},{'g','f'})

    def test_scope_and_strength_upgrade(self):
        old=make();new=copy.deepcopy(old)
        new['claims'][0].update(scope='all catalysts', strength='inferred',metric='intrinsic reaction efficiency')
        self.assertEqual({x['field'] for x in c.compare(old,new)['changes']}, {'scope','strength','metric'})

    def test_source_identity_changed(self):
        old=make();new=copy.deepcopy(old);new['sources'][0]['location']='other experiment';new['sources'][0]['status']='provided'
        self.assertEqual(c.compare(old,new)['changes'][0]['kind'],'source_record_changed')
        self.assertEqual(c.report(new)['status'],'review_required')

    def test_plain_style_not_rewritten(self):
        d=make();d['mode']='replicate';d['constraints']=['flat source, no gloss','local label only']
        self.assertEqual(c.report(d)['status'],'structurally_valid')
        new=copy.deepcopy(d);new['constraints']=['polished 3D']
        self.assertEqual(c.compare(d,new)['changes'][0]['kind'],'constraints_changed')

    def test_no_evidence_not_scientific_pass(self):
        d=make();d['sources'][0]['status']='unknown'
        self.assertIn('unsupported_evidence',{x['code'] for x in c.report(d)['issues']})
        self.assertEqual(c.report(d)['status'],'review_required')

    def test_mixed_source_status_keeps_unknown_link_visible(self):
        d = make()
        d["sources"].append(dict(id="method", location="pairing and interval protocol, not supplied", status="unknown"))
        claim = d["claims"][0]
        claim["evidence_ids"].append("method")
        for strength in ("observed", "derived", "inferred"):
            claim["strength"] = strength
            r = c.report(d)
            self.assertEqual(r["status"], "review_required")
            self.assertEqual([(i["code"], i["field"]) for i in r["issues"]],
                             [("unknown_linked_source", "claims/g/evidence_ids")])
            self.assertIn("method", r["issues"][0]["detail"])
            same = c.compare(d, copy.deepcopy(d))
            self.assertEqual((same["status"], same["changes"]), ("review_required", []))
        d["sources"][0]["status"] = "provided"
        self.assertEqual({i["code"] for i in c.report(d)["issues"]},
                         {"source_not_independently_verified", "unknown_linked_source"})

    def test_mixed_evidence_warning_is_scoped_to_stated_links_and_strength(self):
        d = make()
        d["sources"].append(dict(id="optional", location="other report", status="unknown"))
        self.assertEqual(c.report(d)["issues"], [])
        for strength in ("hypothesis", "unknown"):
            d["claims"][0].update(strength=strength, evidence_ids=["optional", "S1"])
            self.assertEqual(c.report(d)["issues"], [])
        d["claims"][0].update(strength="observed", evidence_ids=["optional"])
        self.assertEqual([i["code"] for i in c.report(d)["issues"]], ["unsupported_evidence"])
        d["sources"][1]["status"] = "verified"
        d["claims"][0]["evidence_ids"] = ["optional", "S1"]
        self.assertEqual(c.report(d)["issues"], [])

    def test_unit_alone_and_missing_condition(self):
        d=make();d['claims'][0].update(metric='%',conditions={})
        self.assertEqual(c.report(d)['status'],'invalid_record')
        self.assertTrue({'unidentified_claim','missing_conditions'}<={x['code'] for x in c.report(d)['issues']})

    def test_metric_is_not_a_compound_unit_or_reference_scale(self):
        d=make(); row=d["claims"][0]
        for metric in ("mA cm⁻²", "mA/cm²", "µmol h⁻¹", "μmol·h^−1", "mmol g−1 h−1",
                       "V vs RHE", "mV vs. Ag/AgCl", "cm⁻¹", "µmol", "mV", "mv"):
            with self.subTest(metric=metric):
                row.update(metric=metric, unit=metric)
                self.assertIn("unidentified_claim", {i["code"] for i in c.report(d)["issues"]})

    def test_named_quantity_is_not_rewritten_or_rejected_as_unit(self):
        d=make(); row=d["claims"][0]
        for metric, unit in (("current density (mA cm⁻²)", "mA cm⁻²"),
                             ("NH₃ formation rate", "µmol h⁻¹"), ("电极电位（V vs RHE）", "V"),
                             ("Raman G band", "cm⁻¹"), ("I_D/I_G", "dimensionless"),
                             ("A/A", "dimensionless"), ("S", "dimensionless"), ("G", "GPa"),
                             ("MS", "counts"), ("surface texture", "dimensionless")):
            with self.subTest(metric=metric):
                row.update(metric=metric, unit=unit)
                self.assertEqual(c.report(d)["status"],"structurally_valid")
                self.assertEqual(c.compare(d,copy.deepcopy(d))["changes"],[])
                self.assertEqual(row["metric"], metric)

    def test_unknown_and_duplicate_ids(self):
        d=make();d['claims'].append(copy.deepcopy(d['claims'][0]));d['representations'][0]['claim_ids']=['missing']
        self.assertTrue({'duplicate_id','unknown_link'}<={x['code'] for x in c.report(d)['issues']})

    def test_same_facts_wrong_emphasis(self):
        old=make();old['primary_claim_ids']=['g'];old['representations'][0]['claim_ids']=['g'];old['representations'].append(dict(id='q',medium='caption',claim_ids=['f'],purpose='support',priority='supporting',evidence_location='caption',editability='text'))
        new=copy.deepcopy(old);new['representations'][0]['claim_ids']=['f'];new['representations'][1]['claim_ids']=['g']
        r=c.compare(old,new)
        self.assertEqual(r['changes'],[])
        self.assertEqual(r['status'],'review_required')
        self.assertEqual({x['code'] for x in r['after']['issues']},{'intended_primary_not_emphasized','unintended_primary_emphasis'})
        self.assertEqual(len(r['representation_changes']),2)

    def test_cross_medium_is_not_scientific_data_mutation(self):
        old=make();new=copy.deepcopy(old);new['representations'][0]['medium']='slide';new['representations'][0]['evidence_location']='slide 2'
        r=c.compare(old,new)
        self.assertEqual(r['changes'],[])
        self.assertEqual({x['field'] for x in r['representation_changes']},{'medium','evidence_location'})
        self.assertEqual(r['status'],'review_required')

    def test_poster_denominator_review_is_not_a_claim_change(self):
        old=make()
        old['claims']=[dict(id='rate',subject='marsh',metric='detected bat pass rate',value=3,
                            unit='passes per valid recorder-night',conditions='12 valid recorder-nights',
                            strength='derived',evidence_ids=['S1'],scope='marsh only')]
        old['sources'][0]['location']='effort table: 36 passes, 12 valid recorder-nights, 4 deployed recorders'
        old['representations'][0].update(medium='poster',claim_ids=['rate'])
        new=copy.deepcopy(old)
        new['reviews']=[dict(id='D',status='needs_revision',location='poster, result line',
                             intended_claim_ids=['rate'],observed_takeaway='3 passes per recorder',
                             evidence='Printed label says “per recorder”, not “per valid recorder-night”.',
                             action='Correct the denominator and recheck the poster.')]
        r=c.compare(old,new)
        self.assertEqual(r['changes'],[])
        self.assertEqual(r['representation_changes'],[])
        self.assertEqual(r['status'],'review_required')
        self.assertEqual([(i['field'],i['code']) for i in r['after']['issues']],[('reviews/D','open_review_issue')])
        row=new['reviews'][0]
        row.update(status='unverified', observed_takeaway='', evidence='', action='Check revised label.')
        self.assertEqual([i['code'] for i in c.report(new)['issues']],['unverified_review'])
        row.update(status='verified', evidence='Revised poster reads “per valid recorder-night”.')
        self.assertEqual(c.report(new)['status'],'structurally_valid')
        row.update(status='not_applicable',location='narration',evidence='No narration in printed poster.')
        self.assertEqual(c.report(new)['status'],'structurally_valid')

    def test_verified_receipt_cannot_follow_an_unexamined_target_silently(self):
        old = make()
        old["reviews"] = [dict(id="R", status="verified", location="paper figure 4a",
                               intended_claim_ids=["g"], evidence="word proof, page 2, caption 4a")]
        for changes in (dict(location="slide 1, panel b"), dict(intended_claim_ids=["f"]),
                        dict(id="new-ID", location="slide 1, panel b")):
            new = copy.deepcopy(old)
            new["reviews"][0].update(changes)
            r = c.compare(old, new)
            self.assertEqual(r["status"], "review_required")
            self.assertEqual((r["changes"], r["representation_changes"]), ([], []))
            self.assertEqual([x.get("recheck") for x in r["review_changes"] if "recheck" in x],
                             ["same_evidence_new_target"])
        new["reviews"][0]["evidence"] = "slide proof export: panel b verified"
        self.assertEqual(c.compare(old, new)["status"], "no_protected_differences")

    def test_review_provenance_is_not_a_mandatory_history_of_notes(self):
        old = make()
        old["reviews"] = [
            dict(id="R1", status="verified", location="slide 1", intended_claim_ids=["g"],
                 evidence="panel readback", action="unchanged"),
            dict(id="R2", status="verified", location="slide 1", intended_claim_ids=["f"],
                 evidence="panel readback"),
            dict(id="N", status="not_applicable", location="narration", action="unused")]
        new = copy.deepcopy(old)
        new["reviews"][0]["action"] = "keep the author's styling"
        del new["reviews"][2]
        new["reviews"].reverse()
        self.assertEqual(c.compare(old,new)["review_changes"], [])
        # Same evidence already covered both claims at this location, albeit in two rows.
        new["reviews"] = [dict(old["reviews"][0], intended_claim_ids=["f","g"])]
        r = c.compare(old, new)
        self.assertEqual((r["changes"],r["status"]), ([], "no_protected_differences"))
        self.assertEqual([x["kind"] for x in r["review_changes"]],
                         ["verification_changed","verification_withdrawn"])
        self.assertFalse(any("recheck" in x for x in r["review_changes"]))
        new["reviews"][0]["intended_claim_ids"].reverse()
        self.assertEqual(r["review_changes"], c.compare(old,new)["review_changes"])
        # A proved receipt can be withdrawn without asserting a scientific change.
        new.pop("reviews")
        r = c.compare(old,new)
        self.assertEqual((r["status"],len(r["review_changes"])), ("no_protected_differences",2))

    def test_unicode_minus_and_exponent_are_numeric_not_free_text(self):
        d = make()
        row = d["claims"][0]
        row.update(metric="potential", value="−0.60", unit="")
        self.assertIn("missing_unit", {i["code"] for i in c.report(d)["issues"]})
        row["unit"] = "V"
        for v in ("-0.60", "-6.0e-1", "−6.0E−1", -0.6):
            other = copy.deepcopy(d)
            other["claims"][0]["value"] = v
            self.assertEqual(c.compare(d, other)["status"], "no_protected_differences")
        row.update(value="mottled − uncoated", unit="")
        self.assertEqual(c.report(d)["status"], "structurally_valid")
        other = copy.deepcopy(d)
        other["claims"][0]["value"] = "mottled - uncoated"
        self.assertEqual(c.compare(d, other)["changes"][0]["field"], "value")

    def test_decimal_tokens_survive_cli_read_and_change_receipt(self):
        # Two synthetic optical frequency ratios; using Python float literals
        # to construct these inputs would destroy the difference before the test.
        d = make()
        d["claims"][0].update(metric="frequency ratio", value="SCALAR", unit="dimensionless")
        template = json.dumps(d)
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp)/"a.json", Path(tmp)/"b.json"
            def compare_tokens(left, right):
                a.write_text(template.replace('"SCALAR"', left))
                b.write_text(template.replace('"SCALAR"', right))
                cmd = [sys.executable, str(SCRIPT), "compare", str(a), str(b)]
                proc = subprocess.run(cmd, capture_output=True, text=True)
                return proc.returncode, json.loads(proc.stdout)
            left, right = "1.00000000000000002", "1.00000000000000003"
            rc, out = compare_tokens(left, right)
            self.assertEqual((rc, out["status"]), (2, "review_required"))
            self.assertEqual([(x["field"], x["before"], x["after"]) for x in out["changes"]],
                             [("value", left, right)])
            rc, out = compare_tokens(left, '"1.000000000000000020"')
            self.assertEqual((rc, out["status"]), (0, "no_protected_differences"))
            # Ordinary decimal endpoints remain JSON numbers, not mandatory strings.
            rc, out = compare_tokens("0.125", "0.375")
            self.assertEqual((rc, out["changes"][0]["before"], out["changes"][0]["after"]),
                             (2, 0.125, 0.375))

    def test_cli_controls(self):
        with tempfile.TemporaryDirectory() as td:
            x=Path(td)/'a.json';y=Path(td)/'b.json';x.write_text(json.dumps(make()));y.write_text(json.dumps(make()))
            proc=subprocess.run([sys.executable,str(SCRIPT),'compare',str(x),str(y)],capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(proc.stdout)['status'],'no_protected_differences')
            y.write_text('{"mode":"design","mode":"review"}')
            proc=subprocess.run([sys.executable,str(SCRIPT),'validate',str(y)],capture_output=True,text=True)
            self.assertEqual(proc.returncode,2);self.assertEqual(json.loads(proc.stdout)['status'],'invalid_record')

    def test_review_unproved_and_unknown_link(self):
        d=make();d['reviews']=[dict(id='r',status='verified',location='panel A', intended_claim_ids=['g'],evidence='')]
        self.assertIn('unproved_review',{i['code'] for i in c.report(d)['issues']})

if __name__=='__main__': unittest.main()
