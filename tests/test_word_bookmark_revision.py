"""Build real transitional DOCX packages, then exercise the same installed revision CLI as SVG."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scientific-communication/scripts/review_caption_revision.py"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
BEFORE = "Table 2. Chamber door dwell time."
AFTER = "Table 2. The door remained open from 4 to 11 s."
P = '<w:p w14:paraId="148E1521">'
START = '<w:bookmarkStart w:id="32" w:name="DoorDwell"/>'
END = '<w:bookmarkEnd w:id="32"/>'
PROPS = '<w:pPr><w:pStyle w:val="Caption"/></w:pPr>'


def run_text(text):
    return '<w:r><w:t xml:space="preserve">' + text + '</w:t></w:r>'


def target(text=BEFORE):
    return P + PROPS + START + run_text(text) + END + "</w:p>"


def simple(text):
    return "<w:p>" + run_text(text) + "</w:p>"


def package(path, *, body=None, docid="375A1628", style_extra="", numbering="", settings_extra="",
            main_target="word/document.xml", xml_replace=None):
    if body is None:
        body = simple("Cycle notes.") + target()
    ns = f'xmlns:w="{W}" xmlns:w14="{W14}" xmlns:mc="{MC}" mc:Ignorable="w14"'
    parts = {
        "word/document.xml": f'<w:document {ns}><w:body>{body}<w:sectPr/></w:body></w:document>',
        "word/settings.xml": f'<w:settings {ns}><w14:docId w14:val="{docid}"/>{settings_extra}</w:settings>',
        "word/styles.xml": f'<w:styles {ns}><w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
                           f'<w:name w:val="Normal"/>{style_extra}</w:style>'
                           '<w:style w:type="paragraph" w:styleId="Caption"><w:name w:val="Caption"/>'
                           '<w:basedOn w:val="Normal"/></w:style></w:styles>',
    }
    types = {"document": "document.main", "settings": "settings", "styles": "styles"}
    if numbering:
        parts["word/numbering.xml"] = f'<w:numbering {ns}>{numbering}</w:numbering>'
        types["numbering"] = "numbering"
    parts["[Content_Types].xml"] = (f'<Types xmlns="{CT}"><Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' + "".join(
        f'<Override PartName="/word/{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.'
        f'wordprocessingml.{kind}+xml"/>' for n, kind in types.items()) + "</Types>")
    parts["_rels/.rels"] = (f'<Relationships xmlns="{REL}"><Relationship Id="rId1" '
        f'Type="{OFFICE}officeDocument" Target="{main_target}"/></Relationships>')
    parts["word/_rels/document.xml.rels"] = (f'<Relationships xmlns="{REL}">' + "".join(
        f'<Relationship Id="rId{i}" Type="{OFFICE}{n}" Target="{n}.xml"/>'
        for i, n in enumerate(types, 1) if n != "document") + "</Relationships>")
    if xml_replace:
        name, old, new = xml_replace
        assert old in parts[name]
        parts[name] = parts[name].replace(old, new)
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as z:
        for name, xml in parts.items():
            z.writestr(name, xml)


class WordBookmarkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.doc = self.d / "draft.docx"
        package(self.doc)
        self.sheet = self.d / "door.csv"
        self.sheet.write_text("worksheet_id,measurement_id,document_id,bookmark,start_s,end_s\n"
                              "timer-sheet,cycle-l,375A1628,DoorDwell,4,11\n")
        self.offer()

    def cli(self, *args, code=0):
        def snap():
            return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.d.iterdir()}
        before = snap()
        cmd = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.d, capture_output=True)
        self.assertEqual(before, snap())
        self.assertEqual(cmd.returncode, code, (cmd.stdout, cmd.stderr))
        self.assertFalse(cmd.stderr)
        return json.loads(cmd.stdout)

    def save(self, name, value):
        (self.d / name).write_text(json.dumps(value))

    def offer(self, text_only=False):
        self.csv_args = [] if text_only else ["--worksheet", self.sheet.name]
        deps = [] if text_only else ["--row", "cycle-l", "--field", "start_s", "--field", "end_s"]
        self.proposal = self.cli("propose", "--manuscript", self.doc.name, "--bookmark", "DoorDwell",
                                 *self.csv_args, *deps, "--replacement", AFTER)
        self.save("proposal.json", self.proposal)
        self.decision()

    def decision(self, choice="accept"):
        self.save("decision.json", self.cli("decide", choice, "proposal.json"))

    def check(self, op="recheck", code=0):
        result = self.cli(op, "proposal.json", "decision.json", "--manuscript", self.doc.name,
                          *self.csv_args, code=code)
        if code:
            self.assertEqual(result["status"], "needs_review")
            self.assertNotIn("preview", result)
        return result

    def test_copy_edit_new_position_plain_run_split_and_reassigned_pairing_id(self):
        # The same wording also occurs unbookmarked: never use a quotation/ordinal search.
        same = target().replace('w:id="32"', 'w:id="90"').replace(run_text(BEFORE),
                               run_text("Table 2. ") + run_text("Chamber door dwell time."))
        package(self.doc, body=simple(BEFORE) + simple("New lead-in.") + same)
        report = self.check()
        self.assertEqual(report["status"], "fresh_preview")
        self.assertEqual(report["preview"], {"before": BEFORE, "after": AFTER})
        self.assertEqual(report["selection"]["paragraph_id"], "148E1521")
        self.assertNotEqual(report["base_sha256"]["manuscript"], report["checked_sha256"]["manuscript"])
        self.assertEqual(report["checked_sha256"]["manuscript"], hashlib.sha256(self.doc.read_bytes()).hexdigest())

    def test_paired_word_proofing_marks_preserve_exact_text_and_source(self):
        def mark(kind):
            return '<w:proofErr w:type="' + kind + '"/>'
        def proofed(text):
            first, rest = text.split(" ", 1)
            return target(text).replace(run_text(text),
                mark("gramStart") + mark("spellStart") + run_text(first) + mark("spellEnd") +
                run_text(" " + rest) + mark("gramEnd"))
        package(self.doc, body=proofed(BEFORE))
        self.assertEqual(self.check()["preview"], {"before": BEFORE, "after": AFTER})
        package(self.doc, body=proofed(AFTER))
        self.assertEqual(self.check("verify-text")["readback"]["target"]["paragraph_text"], AFTER)
        self.sheet.write_text(self.sheet.read_text().replace(",4,11", ",4,15"))
        self.check("verify-text", code=2)

    def test_proofing_markers_do_not_hide_other_markup_or_incomplete_ranges(self):
        begin='<w:proofErr w:type="spellStart"/>'; end='<w:proofErr w:type="spellEnd"/>'
        text=run_text(AFTER)
        for inside in (begin + text, text + end, begin + begin + text + end + end,
                       begin + text + '<w:proofErr w:type="gramEnd"/>',
                       '<w:proofErr w:type="other"/>' + text,
                       '<w:proofErr w:type="spellStart" w:id="9"/>' + text + end,
                       '<w:proofErr w:type="spellStart"><w:r/></w:proofErr>' + text + end,
                       '<w:proofErr w:type="spellStart">different</w:proofErr>' + text + end,
                       begin + '<w:ins w:id="7">' + text + '</w:ins>' + end,
                       begin + '<w:fldSimple w:instr="REF Current">' + text + '</w:fldSimple>' + end):
            with self.subTest(inside=inside):
                package(self.doc, body=target(AFTER).replace(text, inside))
                self.check("verify-text", code=2)
        package(self.doc, body=target(AFTER).replace(START, begin + START).replace(END, end + END))
        self.check("verify-text", code=2)

    def test_changed_native_bindings_or_renumbered_text(self):
        other = '<w:p w14:paraId="013A8252">'
        cases = [
            dict(docid="375A1629"), dict(body=target().replace("148E1521", "013A8252")),
            dict(settings_extra='<w14:docId w14:val="375A1628"/>'), dict(docid="00000000"),
            dict(body=target().replace(' w14:paraId="148E1521"', "")),
            dict(body=target().replace('w:name="DoorDwell"', 'w:name="DoorLatch"') + simple(BEFORE)),
            dict(body=target(BEFORE.replace("Table 2", "Table 3"))),
            dict(body=target() + P + run_text("Another body paragraph.") + "</w:p>"),
            dict(body=target() + other + START.replace("DoorDwell", "doordwell").replace('"32"', '"33"')
                      + run_text("Elsewhere.") + END.replace('"32"', '"33"') + "</w:p>"),
            dict(body=target() + other + END + "</w:p>"),
            dict(body=target().replace(PROPS, "")), dict(main_target="word/different.xml"),
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                package(self.doc, **changes)
                self.check(code=2)

    def test_refuse_unsafe_ranges_complex_markup_and_numbering(self):
        wrapped = lambda name, text: f'<w:{name}>{text}</w:{name}>'
        cases = [
            dict(body=target().replace(START, run_text("Prefix. ") + START)),
            dict(body=target().replace(END, "</w:p><w:p>" + END)),
            dict(body=wrapped("tbl", wrapped("tr", wrapped("tc", target())))),
            dict(body='<w:p><w:pPr><w:rPr><w:del w:id="6" w:author="Reviewer"/></w:rPr></w:pPr>'
                      + run_text("Joined text.") + "</w:p>" + target()),
            dict(body=target().replace(run_text(BEFORE), wrapped("ins", run_text(BEFORE)))),
            dict(body=target().replace(run_text(BEFORE), wrapped("hyperlink", run_text(BEFORE)))),
            dict(body=target().replace('<w:r>', '<w:r><w:rPr><w:i/></w:rPr>')),
            dict(body=target().replace(run_text(BEFORE), run_text("Table 2. ") +
                      '<w:r><w:rPr><w:b/></w:rPr><w:t>Door dwell.</w:t></w:r>')),
            dict(body=target().replace(run_text(BEFORE), '<w:fldSimple w:instr="SEQ Table">' + run_text(BEFORE)
                      + "</w:fldSimple>")),
            dict(body='<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r>'
                      '<w:fldChar w:fldCharType="separate"/></w:r></w:p>' + target() +
                      '<w:p><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>'),
            dict(body='<w:p><w:moveFromRangeStart w:id="5" w:name="move"/></w:p>' + target() +
                      '<w:p><w:moveFromRangeEnd w:id="5"/></w:p>'),
            dict(body=target().replace(PROPS, '<w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr>')),
            dict(style_extra='<w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr>'),
            dict(numbering='<w:abstractNum w:abstractNumId="7"><w:lvl w:ilvl="0">'
                           '<w:pStyle w:val="Caption"/></w:lvl></w:abstractNum>'),
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                package(self.doc, **changes)
                self.check(code=2)

    def test_data_dependency_and_current_native_text_readback(self):
        self.check("verify-text", code=2)
        package(self.doc, body=target(AFTER))
        r = self.check("verify-text")
        self.assertEqual(r["readback"]["target"]["paragraph_text"], AFTER)
        self.assertEqual(self.check(), dict(r, operation="recheck"))
        self.assertEqual(r["readback"]["evidence"]["cells"], {"start_s": "4", "end_s": "11"})
        self.sheet.write_text(self.sheet.read_text().replace(",4,11", ",4,15"))
        self.check("verify-text", code=2)
        self.check(code=2)
        package(self.doc)
        self.check(code=2)

    def test_text_only_cannot_silently_gain_or_drop_worksheet_and_defer_stays_quiet(self):
        self.csv_args = []
        self.check(code=2)
        self.offer(text_only=True)
        self.decision("defer")
        package(self.doc, body=simple("Door observation notes.") + target())
        r = self.check()
        self.assertEqual((r["status"], set(r["checked_sha256"])), ("quiet_deferred", {"manuscript"}))
        self.assertNotIn("preview", r)
        self.assertNotIn("fields", r["selection"])
        self.csv_args = ["--worksheet", self.sheet.name]
        self.check(code=2)

    def test_non_latin_bookmark_and_text_only_proposal(self):
        package(self.doc, body=target().replace("DoorDwell", "箱门间隔").replace(BEFORE, "箱门保持开启。"))
        offer = self.cli("propose", "--manuscript", self.doc.name, "--bookmark", "箱门间隔",
                         "--replacement", "箱门保持开启，具体时长见表。")
        self.assertEqual(offer["proposal"]["bound"]["target"]["bookmark"], "箱门间隔")
        self.assertNotIn("evidence", offer["proposal"]["bound"])

    def test_unsupported_package_fails_closed(self):
        self.doc.write_bytes(b"This is not an OPC file.")
        self.check(code=2)
        package(self.doc)
        # Duplicate member is intentionally defective; don't let the ZIP reader select one silently.
        import warnings
        with warnings.catch_warnings(), ZipFile(self.doc, "a") as z:
            warnings.simplefilter("ignore", UserWarning)
            z.writestr("word/document.xml", z.read("word/document.xml"))
        self.check(code=2)


if __name__ == "__main__":
    unittest.main()
