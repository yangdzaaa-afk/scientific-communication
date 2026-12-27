#!/usr/bin/env python3
"""Compare selected, source-located quantitative statements; never choose the correct value."""
import argparse, hashlib, json, re, sys, zipfile
from decimal import Decimal
from pathlib import Path
from xml.etree.ElementTree import ParseError
from plan_storyline import raw_docx, LIMIT

NUMBER=r'[+−-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[Ee][+−-]?[0-9]+)?'
UNIT_SET=set('mV µV V mA A MPa kPa Pa mm cm nm µm m kg mg g ms µs s min h Hz °C K mL µL L %'.split()) | {'percentage points','percentage point','个百分点'}
FIG=re.compile(r'(?<![A-Za-z])(?:fig(?:ure)?\.?\s*|图\s*)(S?\s*\d+)\s*(?:\(([a-z])\)|([a-z])(?![a-z]))?',re.I)
PANEL=re.compile(r'(?<!\w)\(([a-z])\)\s*(?=[A-Za-z\u3400-\u9fff])')
CHAIN=re.compile(r'^\s*(?:[–—-]\s*[(]?[a-z0-9]|(?:,|/|and\b|or\b|to\b|至|、)\s*(?:S?\d|\([a-z]\)|[a-z](?!\w)))',re.I)
TYPES={'prediction':'prediction intervals?|预测区间','confidence':'confidence intervals?|置信区间','credible':'credible intervals?|可信区间','SD':'standard deviations?|标准差','SEM':'standard errors?(?: of the mean)?|标准误'}
ABBR={'PI':'prediction','CI':'confidence','SD':'SD','SEM':'SEM'}
BOUNDS=re.compile(r'(?:[<>≤≥≈~±]|\b(?:roughly|approximately|around|at least|at most|more than|less than|up to|between|than|per|excluding|planned)|\d\s*(?:of|[-–—/]))\s*$',re.I)
NEG=re.compile(r'\b(?:no|not|instead of|rather than|without)\b|并非|不是|不等于',re.I)
REF=re.compile(r'^\s*\(?(?:vs\.?|versus|relative to|referenced to|相对于)\s*([^;；。]+)',re.I)
def literal(t):
    t=t.strip()
    if not t:raise ValueError('provide a nonempty source phrase')
    return (r'(?<![A-Za-z0-9_])' if t[0].isascii() and t[0].isalnum() else '')+r'\s+'.join(map(re.escape,t.split()))+(r'(?![A-Za-z0-9_])' if t[-1].isascii() and t[-1].isalnum() else '')
def has(t,q):return bool(re.search(literal(q),t))
def source(p):
    if not p.is_file() or p.stat().st_size>LIMIT:raise ValueError('expected a regular file <=16 MiB')
    data=p.read_bytes();suffix=p.suffix.lower()
    if suffix=='.docx':rows=raw_docx(data)
    elif suffix in ('.txt','.md','.markdown'):
        txt=data.decode('utf-8-sig')
        if '\0' in txt:raise ValueError('binary text source')
        rows=[]; fence=None
        for i,line in enumerate(txt.splitlines(),1):
            t=line.strip()
            if not t:continue
            loc='line '+str(i)
            marker=re.match(r'^(\x60{3,}|~{3,})',t) if suffix!='.txt' else None
            if marker:
                if not fence:fence=marker[0];rows.append(('barrier','fenced block',loc))
                elif marker[0][0]==fence[0] and len(marker[0])>=len(fence) and t==marker[0]:fence=None
                continue
            if fence:continue
            rows.append(('barrier' if suffix!='.txt' and (t.startswith('|') or ' | ' in t) else 'passage',line,loc))
    else:raise ValueError('readable inputs: ordinary .docx or UTF-8 text/Markdown')
    return hashlib.sha256(data).hexdigest(),rows
def fig(m):return re.sub(r'\s+','',m[1]).upper(),(m[2] or m[3] or '').lower()
def segments(line):
    t=line.strip();m=FIG.match(t);head=fig(m) if m and re.match(r'\s*[:：.。|]',t[m.end():]) else None
    active=head
    for sentence in re.split(r'(?<=[。！？;；])|(?<!Fig\.)(?<!fig\.)(?<!vs\.)(?<! al\.)(?<=[.!?])\s+',t):
        starts=[0]+[x.start() for x in PANEL.finditer(sentence) if x.start() and head]+[len(sentence)]
        for i,j in zip(starts,starts[1:]):
            q=sentence[i:j].strip()
            if not q:continue
            mk=PANEL.match(q) if head else None
            if mk:active=(head[0],mk[1].lower())
            refs=list(FIG.finditer(q));scope={fig(x) for x in refs} or ({active} if active else set())
            vague=any(CHAIN.match(q[x.end():]) for x in refs) or bool(re.search(r'\bet al\.|\b(?:their|published) fig|文献中的?图',q,re.I))
            yield q,scope,vague
def groups(q):
    tags={m[1].lower()+':'+m[2] for m in re.finditer(r'(?i:\b(group|arm|lot|batch|site|cohort))\s+([A-Z](?:[-_]?\d+)?|\d+)(?![\w-])',q)}
    tags.update('group:'+m[1] for m in re.finditer(r'(?<![A-Za-z0-9])([A-Z]|\d+)组',q))
    tags.update(m[1].lower()+':'+m[2]+m[3] for m in re.finditer(r'\b(at|under|after|before)\s+('+NUMBER+r')\s*(°C|K|h|min|ms|s|MPa|kPa|Pa)(?![A-Za-z/])',q))
    return sorted(tags)
def bound(pre,q):return bool(BOUNDS.search(pre.rstrip()) or NEG.search(q))
def counts(q,sub):
    entity=literal(sub);found=[]
    for pat in (r'(?<![A-Za-z0-9_.,−+/–—-])(?P<n>[0-9]+)\s*'+entity,entity+r'\s*\(\s*n\s*=\s*(?P<n>[0-9]+)\s*\)'):
        for m in re.finditer(pat,q):
            found.append(dict(token=m[0],value=m['n'],unit=sub,unclear=bound(q[:m.start()],q)))
    return found
def scalars(q,sub,unit):
    choices='|'.join(map(re.escape,sorted(UNIT_SET|{unit},key=lambda x:(-len(x),x))))
    found=[]
    for m in re.finditer(r'(?<![A-Za-z0-9_.,+−-])(?P<n>'+NUMBER+r')\s*(?P<u>'+choices+r')(?![A-Za-z0-9_])',q):
        pre=q[:m.start()];tail=q[m.end():]
        if not re.search(literal(sub)+r'\s*(?:(?i:is|are|was|were|equals|reached|of|averaged)|[为是=:：])?\s*$',pre):continue
        ref=REF.match(tail) if m['u'] in ('V','µV','mV') else None
        unclear=bound(pre,q) or bool(re.match(r'\s*(?:[/×·^⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]|[A-Za-zµ]+(?:[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]|[-+]\d))',tail))
        found.append(dict(token=m[0],value=m['n'],unit=m['u'],reference=ref[1].strip().rstrip('.').rstrip() if ref else None,unclear=unclear))
    return found
def intervals(q):
    found=[]; bare_parentheticals={}
    for k,pat in TYPES.items():
        rx=r'(?<![A-Za-z])(?:(?i:'+pat+')'+''.join('|'+a for a,b in ABBR.items() if b==k)+r')(?![A-Za-z])'
        for m in re.finditer(rx,q):
            # A directly repeated conventional abbreviation is one definition, not two.
            if m[0] in ABBR and (m.start(),k) in bare_parentheticals:continue
            annotation=re.match(r'\s*\(\s*(PI|CI|SD|SEM)\s*\)',q[m.end():])
            if annotation and ABBR[annotation[1]]==k:
                bare_parentheticals[(m.end()+annotation.start(1),k)]=True
            pre=q[:m.start()].rstrip();lv=re.search(r'(?<![\d.−+-])(\d+(?:\.\d+)?)\s*%\s*$',pre)
            est=re.match(r'\s+(?:for|of)\s+(?:the |a |an )?(.+?)[.。;；]?$',q[m.end()+(annotation.end() if annotation and ABBR[annotation[1]]==k else 0):],re.I)
            bad=bound(pre,q) or bool(lv and (bound(pre[:lv.start()],q) or Decimal(lv[1])>100))
            found.append(dict(token=m[0],kind=k,level=lv[1] if lv else None,estimand=est[1] if est else None,unclear=bad))
    return found
def evidence(p,mode,sub,unit,cond,at,target):
    sha,rows=source(p);hits=[];other=[];omitted=[];matched=unselected=0
    for typ,line,loc in rows:
        if typ=='barrier' or len(line)>12000:omitted.append(loc);continue
        for q,scope,vague in segments(line):
            if mode=='band':
                if target not in scope:continue
                v=intervals(q)
                if not v:continue
                if vague or len(scope)!=1:
                    for x in v:x['unclear']=True
            else:
                if not has(q,sub):continue
                v=counts(q,sub) if mode=='cohort' else scalars(q,sub,unit)
            e=dict(location=loc,quote=q,context=line,tokens=v,scope_cues=groups(q))
            if (cond and not has(q,cond)) or (at and not has(q,at)):
                unselected+=1
                if len(other)<3:other.append(e)
            else:
                matched+=1
                if len(hits)<8:hits.append(e)
    return dict(file=str(p),sha256=sha,condition=cond,at=at,evidence=hits,evidence_count=matched,other_contexts_count=unselected,other_context_examples=other,omitted_blocks=omitted)
def analyze(a):
    if a.left.samefile(a.right):raise ValueError('provide two distinct physical inputs')
    mode='cohort' if a.cohort else ('band' if a.band else 'metric');subject=a.cohort or a.band or a.metric
    if not subject or not subject.strip():raise ValueError('empty comparison subject')
    if a.unit is not None and not a.unit.strip():raise ValueError('empty unit')
    if (mode=='metric')!=bool(a.unit):raise ValueError('provide --unit for --metric only')
    if a.right_condition and not a.condition:raise ValueError('--right-condition needs --condition')
    cond=[a.condition,a.right_condition if a.right_condition is not None else a.condition];target=None
    if mode=='band':
        m=FIG.fullmatch(subject.strip())
        if not m:raise ValueError('--band needs one explicit Figure number and optional single panel')
        target=fig(m)
    s=[evidence(p,mode,subject,a.unit,c,at,target) for p,c,at in zip((a.left,a.right),cond,(a.left_at,a.right_at))]
    r=dict(selection=dict(mode=mode,subject=subject,unit=a.unit),sources=s,compared=False,differences=[],scope='Only the selected written statements. No certification of population, estimand, scientific equivalence or source data; no unit conversion or document edit.')
    def done(st,why):
        if st in ('selected_numbers_match','selected_descriptions_match') and any(x['omitted_blocks'] for x in s):
            st='selected_fields_match_partial_coverage';why+=' Other blocks were omitted; inspect them separately.'
        return dict(r,status=st,next=why)
    if not all(x['evidence'] for x in s):
        if any(x['omitted_blocks'] for x in s):return done('source_coverage_incomplete','Inspect omitted blocks and the original before deciding that a statement is absent.')
        return done('selection_not_found','Check the exact phrase, condition or figure/panel. Missing evidence is neither zero nor agreement.')
    if mode=='metric' and not all(cond):return done('condition_not_bound','Specify a literal result condition from each source to compare scalar values.')
    if cond[0]!=cond[1]:return done('contexts_not_comparable','Different selected conditions: preserve the separate analyses.')
    if any(x['evidence_count']!=1 or len(x['evidence'][0]['tokens'])!=1 for x in s):return done('ambiguous_selection','No unique, directly bound result on each side; inspect context or narrow with --left-at / --right-at.')
    rows=[x['evidence'][0] for x in s]; l,h=[e['tokens'][0] for e in rows]
    if rows[0]['scope_cues']!=rows[1]['scope_cues']:return done('scope_needs_review','Group/lot IDs or printed numerical condition cues differ or are missing on one side. Establish comparable populations first.')
    if l['unclear'] or h['unclear']:return done('ambiguous_statement','An alternative, bound, compound quantity or unclear panel scope prevents exact comparison.')
    if mode=='metric':
        if any(t['unit']!=a.unit for t in (l,h)):return done('units_not_comparable','The printed units differ from the selected unit; do not compare raw values.')
        refs=[v['reference'] for v in (l,h)]
        known=r'^(?:RHE|SHE|NHE|SCE|Ag/AgCl|Fc/Fc[+⁺]|reversible hydrogen electrode|standard hydrogen electrode)(?=[ ,()]|$)'
        if any(v and not re.match(known,v,re.I) for v in refs) or l['reference']!=h['reference'] or (('potential' in subject.lower() or '电位' in subject) and a.unit in ('V','mV','µV') and not l['reference']):
            return done('reference_not_comparable','Electrode reference differs or is unstated; check reference records, not a guessed offset.')
    r['compared']=True
    if mode=='band':
        for f in ('kind','level','estimand'):
            x,y=l[f],h[f];same=Decimal(x)==Decimal(y) if f=='level' and x is not None and y is not None else x==y
            if not same:r['differences'].append(dict(field=f,left=x,right=y))
        if r['differences'] and all(d['left'] is None or d['right'] is None for d in r['differences']):
            return done('interval_detail_not_stated','One description omits a field stated in the other. Do not call that a conflicting interval.')
        if r['differences']:return done('interval_descriptions_differ','Check the band definition, interval computation and estimand. Wording alone does not establish which is correct.')
        return done('selected_descriptions_match','Written interval descriptors match only in the fields shown; unstated targets and actual calculation remain unverified.')
    if Decimal(l['value'].replace('−','-'))!=Decimal(h['value'].replace('−','-')):
        r['differences'].append(dict(field='reported_count' if mode=='cohort' else 'reported_scalar',left=l['value'],right=h['value']))
        return done('reported_numbers_differ','Check sampling units, IDs, exclusions and conditions against originals. Do not choose the correct number from prose.')
    return done('selected_numbers_match','Displayed values match. Membership, unprinted precision and experimental truth were not checked.')
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('left',type=Path);p.add_argument('right',type=Path)
    g=p.add_mutually_exclusive_group(required=True);g.add_argument('--cohort',help='exact counted noun phrase');g.add_argument('--band',help='single figure/panel, e.g. Figure 5b');g.add_argument('--metric',help='exact metric phrase')
    p.add_argument('--condition',help='literal result condition in both clauses; required for scalar comparison');p.add_argument('--right-condition',help='separate right condition, not equivalent');p.add_argument('--unit',help='written scalar unit; no conversion');p.add_argument('--left-at');p.add_argument('--right-at');p.add_argument('--json',action='store_true')
    a=p.parse_args(argv)
    try:r=analyze(a)
    except (OSError, ValueError, ArithmeticError, RuntimeError, ParseError, zipfile.BadZipFile) as e:p.error(str(e))
    if a.json:print(json.dumps(r,ensure_ascii=False,indent=2))
    else:
        print(r['status']+' | '+r['next'])
        for x in r['sources']:
            print(x['file'])
            for e in x['evidence'][:4]:print('  '+e['location']+': '+e['quote'])
            if not x['evidence']:
                for e in x['other_context_examples']:print('  Other context, not compared — '+e['location']+': '+e['quote'])
            if x['evidence_count']>4:print('  Other matching clauses not printed: '+str(x['evidence_count']-4))
            if x['omitted_blocks']:print('  Omitted blocks: '+str(len(x['omitted_blocks'])))
        for d in r['differences']:print('  '+d['field']+': '+str(d['left'])+' | '+str(d['right']))
        print(r['scope'])
    return 0 if r['status'] in ('selected_descriptions_match','selected_numbers_match') else 2
if __name__=='__main__':sys.exit(main())
