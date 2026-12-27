"""Check shared reads through the real packet entry, not a count of helper calls."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

SCRIPTS=Path(__file__).resolve().parents[1]/"scientific-communication"/"scripts"
W="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
QUOTE="The shutter used two encoder plates."

def write_doc(path,text,table=False,large=False):
    def p(q):return "<w:p><w:r><w:t>"+q+"</w:t></w:r></w:p>"
    body=p("Methods")+p("Alignment appears in Figure 1.")
    row=p(text)
    body+=("<w:tbl><w:tr><w:tc>"+row+"</w:tc></w:tr></w:tbl>") if table else row
    with ZipFile(path,'w') as z:
        z.writestr("word/document.xml",'<w:document xmlns:w="'+W+'"><w:body>'+body+'</w:body></w:document>')
        if large:z.writestr('word/media/uninspected.bin',bytes(16*1024*1024))

# Only same-process opens in this synthetic directory; no tracing outside it.
PROBE="""
import os,sys,json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import review_packet as packet,review_response
events=[]
def audit(ev,args):
    if ev=='open' and isinstance(args[0],(str,bytes)):
        p=Path(os.fsdecode(args[0])).absolute()
        if p.parent==Path.cwd(): events.append(p.name)
sys.addaudithook(audit)
if sys.argv[2] in ('replace','during'):
    # Simulate a concurrent user save of a different DOCX at the same name after
    # the anchor phase, just as the response phase begins reading the letter.
    reader=review_response.source
    def replaced(path,**options):
        if sys.argv[2]=='replace' and path.name=='letter.txt':Path('new.docx').replace('current.docx')
        seen=reader(path,**options)
        if sys.argv[2]=='during' and path.name=='current.docx' and 'docx_bytes' in options:
            Path('new.docx').replace('current.docx')
        return seen
    review_response.source=replaced
ec=packet.main(sys.argv[3:])
print(json.dumps(events),file=sys.stderr)
sys.exit(ec)
"""

class PacketDocxSnapshot(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.doc=self.root/'current.docx';write_doc(self.doc,QUOTE)
        (self.root/'letter.txt').write_text('Reviewer 1\nComment 1: State the encoder details.\nResponse: We revised the Methods section of the manuscript to read: “'+QUOTE+'”\n')
        (self.root/'captions.txt').write_text('Figure 1. Alignment.\n')
        self.args=['--main','current.docx','--reply','letter.txt','--captions','captions.txt','--json']

    def go(self,args,action='normal'):
        proc=subprocess.run([sys.executable,'-B','-c',PROBE,str(SCRIPTS),action,*args],cwd=self.root,text=True,capture_output=True)
        self.assertIn(proc.returncode,(0,2),proc.stderr)
        return proc.returncode,json.loads(proc.stdout),json.loads(proc.stderr)

    def test_one_real_open_per_current_package_and_independent_role_extraction(self):
        old=hashlib.sha256(self.doc.read_bytes()).hexdigest()
        rc,r,files=self.go(self.args)
        self.assertEqual((rc,r['findings']),(0,[]));self.assertEqual(files.count('current.docx'),1)
        self.assertEqual(old,hashlib.sha256(self.doc.read_bytes()).hexdigest())
        write_doc(self.doc,QUOTE,table=True)
        rc,r,files=self.go(self.args)
        self.assertEqual(files.count('current.docx'),1)
        self.assertEqual({f['code'] for f in r['findings']},{'limited_docx_coverage'})
        self.assertEqual(r['coverage']['response']['state'],'checked')
        for check,ignored in [('response','captions.txt'),('anchors','letter.txt')]:
            rc,r,files=self.go(self.args+['--check',check]);self.assertEqual(files.count('current.docx'),1);self.assertNotIn(ignored,files)

    def test_changed_current_package_and_duplicate_roles_not_silently_accepted(self):
        write_doc(self.root/'new.docx','Different encoder parts.')
        rc,r,_=self.go(self.args,'replace')
        self.assertEqual((rc,r['coverage']['response']['state']),(2,'unavailable'))
        self.assertTrue(any('changed between checks' in f['message'] for f in r['findings']))
        write_doc(self.doc,QUOTE);write_doc(self.root/'new.docx','Different encoder parts.')
        rc,r,files=self.go(self.args,'during')
        self.assertEqual((rc,r['coverage']['response']['state']),(2,'unavailable'))
        self.assertTrue(any('changed during response inspection' in f['message'] for f in r['findings']))
        # A new invocation reopens the new bytes instead of repeating either the
        # old quotation match or the previous transient change error.
        _,r,files=self.go(self.args);self.assertEqual(files.count('current.docx'),1)
        self.assertIn('not_located_in_target',{f['code'] for f in r['findings']})
        _,r,_=self.go(self.args+['--previous-main','current.docx'])
        self.assertTrue(any('same physical file' in f['message'] for f in r['findings']))

    def test_large_package_keeps_response_specific_word_part_limit(self):
        # The anchor reader refuses a >16 MiB package; a small document.xml in
        # the same package is still eligible for independent response inspection.
        write_doc(self.doc,QUOTE,large=True)
        rc,r,files=self.go(self.args);self.assertEqual(rc,2)
        self.assertEqual(r['coverage']['response']['state'],'checked')
        self.assertIn('input_error',{f['code'] for f in r['findings']})
        self.assertNotIn('not_located_in_target',{f['code'] for f in r['findings']})
        self.assertEqual(files.count('current.docx'),1)
