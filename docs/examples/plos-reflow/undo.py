"""Undo this single authorized, fully synthetic transformation into a NEW directory.
Usage: python undo.py inverse-delta.zip after-directory NEW-output-directory
"""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from io import BytesIO
from hashlib import sha256
import json,sys
def digest(b):return sha256(b).hexdigest()
def read(b):
 with ZipFile(BytesIO(b)) as z:
  if len(z.namelist())!=len(set(z.namelist())):raise ValueError('ambiguous package')
  return {n:z.read(n) for n in z.namelist()}
def pack(parts):
 b=BytesIO()
 with ZipFile(b,'w') as z:
  for n,v in sorted(parts.items()):
   i=ZipInfo(n,(2000,1,1,0,0,0));i.compress_type=ZIP_DEFLATED;i.external_attr=0o600<<16;i.create_system=3;z.writestr(i,v,compresslevel=6)
 return b.getvalue()
delta_path,src,dest=map(Path,sys.argv[1:4]);d=read(delta_path.read_bytes());pending={}
if dest.exists():raise SystemExit('Destination already exists: no files written')
for a in json.loads(d['changes.json']):
 for n in (a['after_name'],a['before_name']):
  if Path(n).name!=n or n not in ('Main.docx','S1_Table.docx','SI.docx'):raise SystemExit('Invalid item')
 b=(src/a['after_name']).read_bytes()
 if digest(b)!=a['after_sha256']:raise SystemExit('Source differs from saved conversion: no files written')
 pp=read(b)
 for n in a['restore']:pp[n]=d[a['tag']+'/'+n]
 for n in a['remove']:pp.pop(n,None)
 restored=pack(pp)
 if digest(restored)!=a['before_sha256']:raise SystemExit('Inverse verification failed: no files written')
 pending[a['before_name']]=restored
dest.mkdir()
for n,v in pending.items():(dest/n).write_bytes(v);print(n,digest(v))
