#!/usr/bin/env python3
"""Compare selected, source-located quantitative statements; never choose the correct value."""
import argparse, csv, hashlib, io, json, re, sys, zipfile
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
# A selected unit must not silently consume only the first factor of a
# space-separated compound (Pa s, N m, J K, etc.). Use the caller's
# exact compound label if supplied; do not perform dimensional conversion.
_UNIT_FACTOR = UNIT_SET - {'percentage points','percentage point','个百分点','%'} | set(
    'N J W C F H S T Wb Bq Gy Sv kat mol cd sr rad lm lx Ω Ohm ohm'.split())
_TRAILING_UNIT_FACTOR = re.compile(
    r'^[^\S\n]+(?:(?i:per)|'+'|'.join(re.escape(x) for x in sorted(_UNIT_FACTOR,key=lambda x:(-len(x),x)))
    +r')(?![\w])')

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
NUMERIC_CUE=re.compile(r'(?i:\b(at|under|after|before))\s+('+NUMBER+r')\s*(°C|K|h|min|ms|s|MPa|kPa|Pa)(?![A-Za-z/])')

def groups(q):
    tags={m[1].lower()+':'+m[2] for m in re.finditer(r'(?i:\b(group|arm|lot|batch|site|cohort))\s+([A-Z](?:[-_]?\d+)?|\d+)(?![\w-])',q)}
    tags.update('group:'+m[1] for m in re.finditer(r'(?<![A-Za-z0-9])([A-Z]|\d+)组',q))
    tags.update(m[1].lower()+':'+m[2]+m[3] for m in NUMERIC_CUE.finditer(q))
    return sorted(tags)

def safe_cue_case(left,right):
    # Never use casing alone to establish comparability if any other wording
    # changed; the bounded cue inventory cannot understand every condition.
    def written(q):return {m.groups() for m in NUMERIC_CUE.finditer(q)}
    def normalized(q):
        return NUMERIC_CUE.sub(lambda m:m[1].lower()+m[0][len(m[1]):],q).rstrip('.;；。')
    return written(left)==written(right) or normalized(left)==normalized(right)

# A lexical guard, not a table of units. Restrict this to symbol-like, directly
# attached written conditions on two otherwise matching cohort statements.
OPAQUE_CUE=re.compile(r'(?i:\b(at|under|after|before))\s+('+NUMBER+r')\s*([A-Za-zµμΩ°%][A-Za-zµμΩ°%/⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺·]*)' + r'(?![\w/⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺·])')
def opaque_cohort_slot(quote,token):
    start=quote.find(token)
    if start<0:return None
    slots=[]
    for m in OPAQUE_CUE.finditer(quote):
        # Opaque symbols like Hz or mPa are not converted or equated. Words
        # such as “sites” are not quantity symbols on spelling alone.
        if NUMERIC_CUE.fullmatch(m[0]) or not any(c.isupper() or c in 'µμΩ°%' for c in m[3]):continue
        pre=quote[:m.start()].strip();tail=quote[m.end():].strip()
        if m.end()<=start:
            # Opening condition, optionally following a recognized condition;
            # no background clause may intervene before the counted entity.
            if pre and not NUMERIC_CUE.fullmatch(pre):continue
            if quote[m.end():start].strip() not in ('',',','，',':'):continue
        else:
            gap=quote[start+len(token):m.start()].strip()
            if (m.start()<start+len(token) or tail.strip('.;；。') or
                not re.fullmatch(r'(?:[A-Za-z-]+(?:\s+[A-Za-z-]+){0,2})?',gap) or
                re.search(r'\b(and|but|or|whereas|while|with|using)\b',gap,re.I)):continue
        frame=quote[:m.start()]+m[1].lower()
        slots.append((frame,tail.rstrip('.;；。'),m[0],Decimal(m[2].replace('−','-')),m[3]))
    return slots[0] if len(slots)==1 else None

def bound(pre,q):return bool(BOUNDS.search(pre.rstrip()) or NEG.search(q))
def counts(q,sub):
    entity=literal(sub);found=[]
    for pat in (r'(?<![A-Za-z0-9_.,−+/–—-])(?P<n>[0-9]+)\s*'+entity,entity+r'\s*\(\s*n\s*=\s*(?P<n>[0-9]+)\s*\)'):
        for m in re.finditer(pat,q):
            found.append(dict(token=m[0],value=m['n'],unit=sub,unclear=bound(q[:m.start()],q)))
    return found
# A trailing note can negate reporting uncertainty without negating the stated
# measurement. Keep the original quote; do not ignore other negations or qualifiers.
UNCERTAINTY_NOTE=re.compile(r'\s*\((?P<note>(?:no uncertainty estimates? (?:was |were )?(?:reported|supplied|provided)|uncertainty(?: estimates?)? (?:was |were )?not (?:reported|supplied|provided)))\)\s*[.;]?\s*$',re.I)
UNCERTAINTY_METRIC=re.compile(r'\b(?:uncertaint(?:y|ies)|errors?|variance|deviation|spread|precision|interval|SE|SEM|SD|CI)\b|不确定|误差|方差|标准差|区间',re.I)
# Only an immediately attached, explicit count basis on a printed percentage.
# Do not search neighboring text for a denominator or infer one from the percent.
COUNT_START=re.compile(r'^\s*[(（]\s*[0-9]+\s+(?:out\s+)?of\b',re.I)
COUNT_BASIS=re.compile(r'^\s*(?P<open>[（(])\s*(?P<n>[0-9]+)\s+(?:out\s+)?of\s+(?P<d>[0-9]+)(?:\s+(?P<label>[^\W\d_][\w-]*(?:\s+[^\W\d_][\w-]*){0,7}))?\s*(?P<close>[)）])',re.I)

def scalars(q,sub,unit,selectors=()):
    choices='|'.join(map(re.escape,sorted(UNIT_SET|{unit},key=lambda x:(-len(x),x))))
    found=[]
    for m in re.finditer(r'(?<![A-Za-z0-9_.,+−-])(?P<n>'+NUMBER+r')\s*(?P<u>'+choices+r')(?![A-Za-z0-9_])',q):
        pre=q[:m.start()];tail=q[m.end():]
        if not re.search(literal(sub)+r'\s*(?:(?i:is|are|was|were|equals|reached|of|averaged)|[为是=:：])?\s*$',pre):continue
        ref=REF.match(tail) if m['u'] in ('V','µV','mV') else None
        note=UNCERTAINTY_NOTE.fullmatch(tail)
        measured=q[:m.end()]
        independent_note=(note and not UNCERTAINTY_METRIC.search(sub) and
                          all(has(measured,s) for s in selectors if s))
        unclear=bound(pre,measured if independent_note else q) or bool(_TRAILING_UNIT_FACTOR.match(tail)) or bool(re.match(r'\s*(?:[/×·^⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]|[A-Za-zµ]+(?:[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]|[-+]\d))',tail))
        found.append(dict(token=m[0],value=m['n'],unit=m['u'],reference=ref[1].strip().rstrip('.').rstrip() if ref else None,unclear=unclear))
        if independent_note:found[-1]['uncertainty_note']=note['note']
        if m['u']=='%' and COUNT_START.match(tail):
            basis=COUNT_BASIS.match(tail)
            if (not basis or (basis['open'],basis['close']) not in (('(',')'),('（','）'))
                    or Decimal(basis['d'])==0 or Decimal(basis['n'])>Decimal(basis['d'])
                    or COUNT_START.match(tail[basis.end():])
                    or re.match(r'\s*[+±−–—*/×·÷^=⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺-]',tail[basis.end():])):
                found[-1]['unclear']=True
            else:
                found[-1]['count_basis']=dict(token=basis[0].strip(),numerator=basis['n'],denominator=basis['d'],
                                              counted=' '.join((basis['label'] or '').split()))
    return found
# Narrow explicit contrast markers; never remove qualifiers from the full comparison.
CONTRAST=re.compile(r'\bwhereas\b|(?<=,)\s*(?:while|but)\b|(?<=[，,])\s*(?:但(?:是)?|而(?!且))',re.I)

def contrast_scope(q,sub,unit,token,selectors):
    """Locate an attempted cross-arm binding, not the scientifically correct condition."""
    if not selectors:return []  # No separately selected condition or locator to bind.
    parts=CONTRAST.split(q)
    if len(parts)==1:return []
    # Count mode has no unit; retain the existing scalar evidence key for prior consumers.
    flag='has_selected_count' if unit is None else 'has_selected_scalar'
    if re.match(r'^whereas\b',q,re.I):
        # In “Whereas X, Y”, the leading word itself is not the arm boundary.
        clauses=re.split(r',\s+',q)
        if len(clauses)!=2:
            return [{'quote':q,'selected_phrases':[],flag:False,
                     'note':'Cannot locate a single boundary after the leading contrast.'}]
        parts=[arm for clause in clauses for arm in CONTRAST.split(clause)]
    located=[]
    for arm in (p.strip() for p in parts if p.strip()):
        anchors=[s for s in selectors if has(arm,s)]
        found=counts(arm,sub) if unit is None else scalars(arm,sub,unit)
        present=any(t['token']==token for t in found)
        if present and anchors==selectors:return []
        if present or anchors:
            located.append({'quote':arm,'selected_phrases':anchors,flag:present})
    # Keep the measured arm even if several earlier arms repeat the selector.
    if len(located)>4:
        located=[a for a in located if a[flag]][:1]+[a for a in located if not a[flag]][:3]
    return located or [{'quote':q,'selected_phrases':[],flag:False}]

# Literal parenthetical display key, not a general parser of errors or confidence limits.
MEAN_SPREAD=re.compile(r'[(（]\s*mean\s*±\s*(?:(?P<factor>[0-9]+(?:\.[0-9]+)?)\s*(?:×\s*)?)?(?P<sample>sample\s*)?$',re.I)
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
            width=None
            display=MEAN_SPREAD.search(pre) if k in ('SD','SEM') else None
            if display:
                tail=q[m.end():]
                # A complete literal label may resolve ±; never drop negation, a
                # qualification on the formula, a trailing operation, or an unclear scope.
                close=re.match(r'\s*[)）](?=\s*(?:[.,;:。；，]|$))',tail)
                if close and (not display['sample'] or k=='SD'):
                    width=display['factor'] or '1'
                    bad=bound(pre[:display.start()],q) or Decimal(width)<=0
                else:bad=True
            elif k in ('SD','SEM') and re.search(r'[(（]\s*mean\s*±[^()（）;；]*$',pre,re.I):
                bad=True  # Unsupported multiplier/expression is not a one-unit spread.
            row=dict(token=m[0],kind=k,level=lv[1] if lv else None,estimand=est[1] if est else None,unclear=bad)
            if width is not None:row['spread_multiplier']=width
            found.append(row)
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
                v=counts(q,sub) if mode=='cohort' else scalars(q,sub,unit,(cond,at))
            e=dict(location=loc,quote=q,context=line,tokens=v,scope_cues=groups(q))
            if (cond and not has(q,cond)) or (at and not has(q,at)):
                unselected+=1
                if len(other)<3:other.append(e)
            else:
                matched+=1
                if len(hits)<8:hits.append(e)
    return dict(file=str(p),sha256=sha,condition=cond,at=at,evidence=hits,evidence_count=matched,other_contexts_count=unselected,other_context_examples=other,omitted_blocks=omitted)
def csv_evidence(p, field, where):
    if p.suffix.lower()!='.csv' or not p.is_file() or p.stat().st_size>LIMIT:
        raise ValueError(f'{p}: expected a UTF-8 CSV no larger than 16 MiB')
    data=p.read_bytes()
    txt=data.decode('utf-8-sig')
    if '\0' in txt:raise ValueError(f'{p}: binary CSV')
    reader=csv.reader(io.StringIO(txt,newline=''),strict=True)
    out=dict(file=str(p),sha256=hashlib.sha256(data).hexdigest(),columns={},evidence=[],evidence_count=0,
             other_context_examples=[],omitted_blocks=[])
    try:
        head=next(reader,[])
        for name in [*where,field]:
            if head.count(name)!=1:
                out['binding_issue']=f'Expected exactly one column {name!r}; found {head.count(name)}.'
                return out
            out['columns'][name]=head.index(name)+1
        indices=[(out['columns'][k]-1,v) for k,v in where.items()]
        col=out['columns'][field]-1
        for record,row in enumerate(reader,2):
            end=reader.line_num
            if not row:continue
            if len(row)!=len(head):raise ValueError(f'{p}: row ending on line {end} has {len(row)} fields, expected {len(head)}')
            if any(row[i]!=v for i,v in indices):continue
            out['evidence_count']+=1
            if len(out['evidence'])<4:
                # line_num is the last physical line, including for quoted multiline records.
                literal=row[col]
                key=', '.join(f'{k}={v!r}' for k,v in where.items())
                out['evidence'].append(dict(location=f'CSV record {record} (ends on line {end}), column {col+1}',
                                            quote=f'{key}: {field} = {literal!r}',literal=literal))
    except csv.Error as exc:
        raise ValueError(f'{p}: invalid or unsupported CSV near line {reader.line_num}: {exc}') from exc
    return out


def compare_cells(a):
    if any(x is not None for x in (a.condition,a.right_condition,a.left_at,a.right_at,a.unit)):
        raise ValueError('--cell uses the unit printed in the shared header and exact --where fields, not prose selectors')
    hdr=re.fullmatch(r'(\S[^\r\n]*?)\s+(?:\[([^\[\]\r\n]+)\]|\(([^()\r\n]+)\))',a.cell)
    if not hdr or not (hdr[2] or hdr[3]).strip():
        raise ValueError('--cell needs the same literal quantity header with its unit in brackets or parentheses')
    where=dict(a.where)
    if not where or len(where)!=len(a.where) or a.cell in where or not all(k.strip() and v.strip() for k,v in where.items()):
        raise ValueError('select at least one distinct, nonempty --where KEY VALUE, not the measured column')
    sources=[csv_evidence(p,a.cell,where) for p in (a.left,a.right)]
    r=dict(selection=dict(mode='cell',column=a.cell,where=where),sources=sources,compared=False,differences=[],
           scope='Only the selected printed cells and literal keys. No inference of data identity, other conditions, processing, provenance or scientific correctness; no source edits.')
    def finish(status,action):return dict(r,status=status,next=action)
    if any('binding_issue' in s for s in sources):
        return finish('column_not_bound','Inspect the exact column names, units and data dictionary. Do not substitute a similarly named field.')
    if any(s['evidence_count']!=1 for s in sources):
        return finish('row_not_unique_or_absent','The selected keys must identify exactly one row in each file. Check the observation/condition keys; never take the first matching row.')
    cells=[s['evidence'][0]['literal'] for s in sources]
    if not all(re.fullmatch(NUMBER,c.strip()) for c in cells):
        return finish('cell_not_numeric','A unique selected cell is not a plain decimal scalar. Do not replace a blank, bound or missing token with zero.')
    r['compared']=True
    if Decimal(cells[0].strip().replace('−','-'))!=Decimal(cells[1].strip().replace('−','-')):
        r['differences'].append(dict(field='selected_cell',left=cells[0],right=cells[1]))
        return finish('selected_cells_differ','Check the declared row-to-figure mapping and any documented transformation before revising a claim. Neither file is automatically correct.')
    return finish('selected_cells_match','The selected numeric cells match on the declared keys; this is not validation of the whole figure or analysis.')


def analyze(a):
    if a.left.samefile(a.right):raise ValueError('provide two distinct physical inputs')
    if a.cell is not None:return compare_cells(a)
    if a.where:raise ValueError('--where is only for --cell')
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
    if rows[0]['scope_cues']!=rows[1]['scope_cues'] or not safe_cue_case(rows[0]['quote'],rows[1]['quote']):return done('scope_needs_review','Group/lot IDs or printed numerical condition cues differ or are missing on one side. Establish comparable populations first.')
    if l['unclear'] or h['unclear']:return done('ambiguous_statement','An alternative, bound, compound quantity or unclear panel scope prevents exact comparison.')
    if mode=='metric':
        if any(t['unit']!=a.unit for t in (l,h)):return done('units_not_comparable','The printed units differ from the selected unit; do not compare raw values.')
        refs=[v['reference'] for v in (l,h)]
        known=r'^(?:RHE|SHE|NHE|SCE|Ag/AgCl|Fc/Fc[+⁺]|reversible hydrogen electrode|standard hydrogen electrode)(?=[ ,()]|$)'
        if any(v and not re.match(known,v,re.I) for v in refs) or l['reference']!=h['reference'] or (('potential' in subject.lower() or '电位' in subject) and a.unit in ('V','mV','µV') and not l['reference']):
            return done('reference_not_comparable','Electrode reference differs or is unstated; check reference records, not a guessed offset.')
    if mode in ('cohort','metric'):
        for row,tok,c,at in zip(rows,(l,h),cond,(a.left_at,a.right_at)):
            selectors=list(dict.fromkeys(x for x in (c,at) if x))
            arms=contrast_scope(row['quote'],subject,a.unit,tok['token'],selectors)
            if arms:row['contrast_evidence']=arms
        if any('contrast_evidence' in row for row in rows):
            return done('scope_across_contrast','The selected condition or locator and the '+('count' if mode=='cohort' else 'metric/value')+' could not be bound to the same explicit contrast arm. Check which population or condition the source actually describes; do not compare the numbers yet.')
    if mode=='cohort' and Decimal(l['value'])==Decimal(h['value']):
        u,v=(opaque_cohort_slot(row['quote'],tok['token']) for row,tok in zip(rows,(l,h)))
        if u and v and u[:2]==v[:2] and u[3:]!=v[3:]:
            r['literal_condition_difference']={'left':u[2],'right':v[2],'written_count':l['value']}
            return done('scope_needs_review','The selected count agrees, but its directly attached written quantity differs. Check the specimen groups and conditions in the source; no unit conversion was attempted.')
    if mode=='metric' and a.unit=='%':
        left,right=l.get('count_basis'),h.get('count_basis')
        if (left is None)!=(right is None):
            return done('count_basis_not_bound','Only one percentage has a count basis in the supported adjacent form. Check the denominator and population in the original records; do not infer them from a percentage.')
        if left and right:
            if Decimal(left['denominator'])!=Decimal(right['denominator']) or left['counted']!=right['counted']:
                return done('count_basis_needs_review','The written denominators or counted labels differ. Check the stated subset and observation IDs before comparing these percentages. Neither source is automatically wrong.')
            if Decimal(left['numerator'])!=Decimal(right['numerator']):
                r['differences'].append(dict(field='reported_numerator',left=left['numerator'],right=right['numerator']))
    r['compared']=True
    if mode=='band':
        for f in ('kind','level','estimand','spread_multiplier'):
            x,y=l.get(f),h.get(f)
            same=Decimal(x)==Decimal(y) if f in ('level','spread_multiplier') and x is not None and y is not None else x==y
            if not same:r['differences'].append(dict(field=f,left=x,right=y))
        if r['differences'] and all(d['left'] is None or d['right'] is None for d in r['differences']):
            return done('interval_detail_not_stated','One description omits a field stated in the other. Do not call that a conflicting interval.')
        if r['differences']:return done('interval_descriptions_differ','Check the band definition, interval computation and estimand. Wording alone does not establish which is correct.')
        return done('selected_descriptions_match','Written interval descriptors match only in the fields shown; unstated targets and actual calculation remain unverified.')
    if Decimal(l['value'].replace('−','-'))!=Decimal(h['value'].replace('−','-')):
        r['differences'].append(dict(field='reported_count' if mode=='cohort' else 'reported_scalar',left=l['value'],right=h['value']))
    if r['differences']:
        if any(x['field']=='reported_numerator' for x in r['differences']):
            return done('reported_numbers_differ','The printed numerators differ on the same written denominator and counted label. Check membership and rounding before revising either source.')
        return done('reported_numbers_differ','Check sampling units, IDs, exclusions and conditions against originals. Do not choose the correct number from prose.')
    return done('selected_numbers_match','Displayed values match. Membership, unprinted precision and experimental truth were not checked.')
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('left',type=Path);p.add_argument('right',type=Path)
    g=p.add_mutually_exclusive_group(required=True);g.add_argument('--cohort',help='exact counted noun phrase');g.add_argument('--band',help='single figure/panel, e.g. Figure 5b');g.add_argument('--metric',help='exact metric phrase')
    g.add_argument('--cell',help='one shared, unit-labeled measurement column in two UTF-8 CSV files')
    p.add_argument('--where',nargs=2,action='append',default=[],metavar=('KEY','VALUE'),help='literal CSV row key; repeat for specimen and condition')
    p.add_argument('--condition',help='literal result condition in both clauses; required for scalar comparison');p.add_argument('--right-condition',help='separate right condition, not equivalent');p.add_argument('--unit',help='written scalar unit; no conversion');p.add_argument('--left-at');p.add_argument('--right-at');p.add_argument('--json',action='store_true')
    a=p.parse_args(argv)
    try:r=analyze(a)
    except (OSError, ValueError, ArithmeticError, RuntimeError, ParseError, zipfile.BadZipFile) as e:p.error(str(e))
    if a.json:print(json.dumps(r,ensure_ascii=False,indent=2))
    else:
        print(r['status']+' | '+r['next'])
        for x in r['sources']:
            print(x['file'])
            if x.get('binding_issue'):print('  '+x['binding_issue']+' Row selection not attempted.')
            elif a.cell is not None:print('  Selected rows: '+str(x['evidence_count']))
            for e in x['evidence'][:4]:
                print('  '+e['location']+': '+e['quote'])
                for arm in e.get('contrast_evidence',[]):
                    cues=[repr(v) for v in arm['selected_phrases']]+(['selected count'] if arm.get('has_selected_count') else ['selected metric/value'] if arm.get('has_selected_scalar') else [])
                    print('    '+(', '.join(cues) or arm.get('note','unbound'))+': '+arm['quote'])
            if not x['evidence']:
                for e in x['other_context_examples']:print('  Other context, not compared — '+e['location']+': '+e['quote'])
            if x['evidence_count']>4:print('  Other matching clauses not printed: '+str(x['evidence_count']-4))
            if x['omitted_blocks']:print('  Omitted blocks: '+str(len(x['omitted_blocks'])))
        for d in r['differences']:print('  '+d['field']+': '+str(d['left'])+' | '+str(d['right']))
        print(r['scope'])
    return 0 if r['status'] in ('selected_descriptions_match','selected_numbers_match','selected_cells_match') else 2
if __name__=='__main__':sys.exit(main())
