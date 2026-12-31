#!/usr/bin/env python3
"""Read-only reverse outline and source-pinned reader-path/paragraph-order previews."""
import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

LIMIT = 16 * 1024 * 1024
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
M = '{http://schemas.openxmlformats.org/officeDocument/2006/math}'
NS = {
    'title', 'abstract', 'introduction', 'background', 'methods', 'experimental',
    'materials and methods', 'results', 'discussion', 'results and discussion',
    'conclusion', 'conclusions', 'limitations', 'references', 'figure legends',
    'title and abstract', 'supporting information', '标题', '摘要', '引言', '背景',
    '方法', '实验方法', '结果', '讨论', '结果与讨论', '结论', '局限性', '参考文献', '图注'
}
KIND = re.compile(r'(?<![A-Za-z])(?:(?:fig(?:ure)?s?\.?|tables?)\s*(?:S\s*)?\d+(?:[a-z](?![a-z])|\([a-z]\))?|(?:附|补充)?[图表]\s*S?\d+(?:[a-z](?![a-z])|\([a-z]\))?)', re.I)
LINK = re.compile(r'\b(?:the former|the latter|as noted above|in the preceding|as described below|this difference|this result|these results)\b|前述|上述|如下所示|这一差异|该结果', re.I)
HIDDEN = {W+t for t in ('drawing','pict','object','ins','del','moveTo','moveFrom','sdt','fldChar',
                         'fldSimple','instrText','vanish','webHidden','vertAlign','sym','numPr',
                         'rPrChange','pPrChange','footnoteReference','endnoteReference','txbxContent')}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def recognize(s):
    h = re.sub(r'^(?:\d+(?:\.\d+)*[.)、]?\s+)', '', s).rstrip(':：').strip()
    return h.casefold() in NS


def raw_text(data, suffix):
    """Yield kind, literal text, physical location. A fence/table is a move barrier."""
    txt = data.decode('utf-8-sig')
    if '\0' in txt:
        raise ValueError('binary text input')
    rows, buf, start, fence = [], [], 0, None
    def flush():
        if buf:
            loc = f'line {start}' if len(buf)==1 else f'lines {start}–{start+len(buf)-1}'
            rows.append(('passage', '\n'.join(buf), loc))
            buf.clear()
    for i,line in enumerate(txt.splitlines(), 1):
        trimmed = line.strip()
        if suffix != '.txt':
            marker = re.match(r'^(`{3,}|~{3,})',trimmed)
            if marker:
                flush()
                if not fence:
                    fence=marker[1];rows.append(('barrier','fenced content',f'line {i}'))
                elif marker[1][0]==fence[0] and len(marker[1])>=len(fence) and trimmed==marker[1]:
                    fence=None
                continue
            if fence: continue
            if trimmed.startswith('|') or re.search(r'\s\|\s', trimmed):
                flush()
                if not rows or rows[-1][0]!='barrier' or rows[-1][1]!='table-like content':
                    rows.append(('barrier','table-like content',f'line {i}'))
                continue
        h = re.match(r'^#{1,6}[ \t]+(.+?)\s*#*$',trimmed) if suffix!='.txt' else None
        if h or recognize(trimmed):
            flush();rows.append(('heading',h[1] if h else trimmed,f'line {i}'))
        elif not trimmed: flush()
        elif re.match(r'^(?:[-*+]\s+|\d+[.)]\s+)',trimmed):
            flush();rows.append(('passage',line,f'line {i}'))
        else:
            if not buf:start=i
            buf.append(line)
    flush()
    return rows


def raw_docx(data):
    from word_parts import word_body, xml_part
    import io
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        _, body = word_body(xml_part(z, 'word/document.xml'))
    result=[];pcount=0
    for i,node in enumerate(body,1):
        if node.tag==W+'sectPr':continue
        if node.tag!=W+'p':
            result.append(('barrier','nonparagraph Word content',f'body block {i}'));continue
        pcount+=1;loc=f'body paragraph {pcount}'
        if any(e.tag in HIDDEN or e.tag.startswith(M) or e.tag.endswith('}AlternateContent') for e in node.iter()):
            result.append(('barrier','complex Word paragraph',loc));continue
        text=''.join((e.text or '') if e.tag==W+'t' else ('\t' if e.tag==W+'tab' else '\n')
                     for e in node.iter() if e.tag in {W+'t',W+'tab',W+'br',W+'cr'})
        if not text.strip():continue
        st=node.find('./'+W+'pPr/'+W+'pStyle');style=st.get(W+'val','') if st is not None else ''
        heading=bool(re.fullmatch('Heading[1-9]|Title',style,re.I) or recognize(text.strip()))
        result.append(('heading' if heading else 'passage',text,loc))
    return result


def snippets(text,size=125):
    s=' '.join(text.split())
    return s if len(s)<=2*size+8 else s[:size]+' […] '+s[-size:]


def inventory(paths, supplements=()):
    files=[];points=[];omitted=[];known=set()
    inputs = [(path, 'M' if j == 0 else f'N{j}.', 'manuscript' if j == 0 else 'author_note')
              for j, path in enumerate(paths)]
    inputs.extend((path, f'S{j}.', 'supporting_information') for j,path in enumerate(supplements,1))
    for path,prefix,role in inputs:
        st=path.stat()
        if not path.is_file() or st.st_size>LIMIT:raise ValueError('expected regular input <=16 MiB')
        fid=(st.st_dev,st.st_ino)
        if fid in known:raise ValueError('same physical source supplied twice')
        known.add(fid)
        sf=path.suffix.lower();b=path.read_bytes();fh=digest(b)
        if sf=='.docx':rows=raw_docx(b)
        elif sf in ('.md','.markdown','.txt'):rows=raw_text(b,sf)
        else:raise ValueError('supported inputs: ordinary DOCX, UTF-8 Markdown or text')
        files.append(dict(source=prefix,role=role,file=str(path),sha256=fh))
        group=0;heading='[unclassified]';n=0
        for kind,source,loc in rows:
            if kind=='barrier':
                group+=1;omitted.append(dict(source=prefix,location=loc,omitted=source));continue
            n+=1
            if kind=='heading':heading=source;group+=1
            # Pin source version as well as literal text and occurrence: reject stale plans.
            token=digest((fh+'\n'+loc+'\n'+source).encode())[:12]
            points.append(dict(id=f'{prefix}{n:02d}@{token}',source=prefix,kind=kind,section=heading,
                               location=loc,group=group,text=source,figure_mentions=list(dict.fromkeys(KIND.findall(source)))))
    if not any(p['source']=='M' for p in points):raise ValueError('no readable manuscript headings or passages')
    return files,points,omitted


def changed_context(manuscript, start, end, proposed):
    """Show changed immediate neighbors of literal cues, not inferred antecedents."""
    block = proposed[0]['group']
    def margin(i):
        if 0 <= i < len(manuscript):
            p = manuscript[i]
            if p['kind'] == 'passage' and p['group'] == block:
                return [p]
        return []
    def neighbors(seq):
        return {p['id']: (seq[i-1] if i else None, seq[i+1] if i+1 < len(seq) else None)
                for i, p in enumerate(seq)}
    def context(p):
        return None if p is None else {'id': p['id'], 'location': p['location'], 'excerpt': snippets(p['text'])}
    left, right = margin(start-1), margin(end)
    ordered = left + proposed + right
    before, after = neighbors(left + manuscript[start:end] + right), neighbors(ordered)
    in_span = {p['id'] for p in proposed}
    checks = []
    for p in ordered:
        ident = p['id']
        if before[ident] == after[ident]:
            continue
        shown = set()
        for m in LINK.finditer(p['text']):
            literal = m.group()
            forward = literal.casefold() in ('as described below', '如下所示')
            prev, new = before[ident][int(forward)], after[ident][int(forward)]
            if prev != new and forward not in shown:
                shown.add(forward)  # One comparison per passage and direction.
                checks.append({'id': ident, 'location': p['location'], 'literal': literal,
                               'excerpt': snippets(p['text']), 'outside_order_span': ident not in in_span,
                               'neighbor_direction': 'next' if forward else 'previous',
                               'before': context(prev), 'after': context(new)})
    return checks


def outline(files,points,omitted,question,beats,order,full=False,section=None,find=None,offset=0,limit=40):
    by={p['id']:p for p in points}
    def get(ident):
        if ident not in by:raise ValueError(f'unknown or stale passage ID {ident!r}; regenerate inventory')
        return by[ident]
    def ref(p):
        return {k:p[k] for k in ('id','source','section','kind','location','figure_mentions')}
    if (beats or order) and not (question or '').strip():raise ValueError('specify the reader question for a proposed path/order')
    if len(beats)>40:raise ValueError('select at most 40 reading beats')
    result={'scope':'Text-only editorial preview. Roles and reader question are supplied, not inferred scientific facts. Source evidence has not been independently verified.',
            'sources':files,'omitted':omitted,'reader_question':question,'inventory':[], 'reader_path':[],'order_preview':None}
    if offset<0 or not 1<=limit<=250:raise ValueError('offset must be nonnegative and limit 1–250')
    if (beats or order) and (section or find or offset or limit!=40 or full):
        raise ValueError('inventory filters are not used for a proposed reader path/order')
    if not beats and not order:
        matches=[p for p in points if (section is None or p['section'].casefold()==section.casefold()) and
                 (find is None or find.casefold() in p['text'].casefold())]
        window=matches[offset:offset+limit]
        result['window']={'matched':len(matches),'offset':offset,'shown':len(window),
                          'next_offset':offset+len(window) if offset+len(window)<len(matches) else None}
        result['inventory']=[{**ref(p),('text' if full else 'excerpt'):(p['text'] if full else snippets(p['text']))} for p in window]
    for pick in beats:
        role,ident=pick[:2]
        if not role.strip() or len(role)>220:raise ValueError('provide a short nonempty proposed role')
        p=get(ident)
        item={'proposed_role':role,**ref(p),'text':p['text']}
        if len(pick)==3:
            literal=pick[2]
            if not literal.strip():raise ValueError('quote must not be empty')
            start=p['text'].find(literal)
            if start<0 or p['text'].find(literal,start+1)>=0:
                raise ValueError('quote missing or not unique within its pinned passage; supply more exact context')
            finish=start+len(literal)
            # Reject e.g. '2.4' within '12.4' or '5 s' within '−5 s'. Keep full context regardless.
            prev=p['text'][start-1] if start else ''; nxt=p['text'][finish:finish+1]
            if ((prev and literal[0].isascii() and literal[0].isalnum() and
                 (prev.isascii() and prev.isalnum() or (literal[0].isdigit() and prev in '+−-.'))) or
                (nxt and literal[-1].isascii() and literal[-1].isalnum() and
                 (nxt.isascii() and nxt.isalnum() or (literal[-1].isdigit() and nxt=='.' and
                  p['text'][finish+1:finish+2].isdigit())))):
                raise ValueError('partial term or numerical token; select an intact source phrase')
            item['selected_quote']={'literal':literal,'start_char':start,'end_char_exclusive':finish}
        result['reader_path'].append(item)
    if order:
        ids=order.split(',')
        if len(ids)>100:raise ValueError('order preview is limited to 100 passages')
        if len(ids)<2 or len(ids)!=len(set(ids)):raise ValueError('order needs two or more distinct IDs')
        proposed=[get(i) for i in ids]
        if any(p['source']!='M' or p['kind']!='passage' or p['group']!=proposed[0]['group'] for p in proposed):
            raise ValueError('order only contiguous manuscript prose in one section without omitted material')
        indices=sorted(points.index(p) for p in proposed)
        if indices!=list(range(indices[0],indices[-1]+1)):
            raise ValueError('order must include every passage in its span')
        orig=[points[k] for k in indices]; frozen={p['id']:digest(p['text'].encode()) for p in orig}
        manuscript=[p for p in points if p['source']=='M']
        start=indices[0]; end=indices[-1]+1
        def cues(seq):return list(dict.fromkeys(tag for p in seq for tag in p['figure_mentions']))
        old_cues=cues(manuscript);new_cues=cues(manuscript[:start]+proposed+manuscript[end:])
        result['order_preview']={'changed':ids!=[p['id'] for p in orig], 'original_order':[p['id'] for p in orig],
            'proposed_order':[{'id':p['id'],'location':p['location'],'text':p['text'],'sha256_text':frozen[p['id']]} for p in proposed],
            'literal_figure_table_order':{'before':old_cues,'after':new_cues,'changed':old_cues!=new_cues},
            'reread_after_move':changed_context(manuscript, start, end, proposed),
            'boundary':('Preview only: the proposed order differs. Check transitions, references, formatting and context in the original editor.' if ids!=[p['id'] for p in orig] else 'Preview only: the proposed passage order is unchanged; no rewrite or reorder was applied.')}
    return result


STAGES = ('question', 'method', 'result', 'interpretation', 'conclusion')


def trace_chains(report):
    """Index explicitly assigned passages, never infer a link from proximity."""
    if not report['reader_path'] or report['order_preview']:
        raise ValueError('--chains needs beats or quotes and no reorder')
    def visible(text):
        return any(c.isprintable() and not c.isspace() for c in text)
    if not visible(report['reader_question']):
        raise ValueError('provide a visible reader question')
    roles = {f['source']: f['role'] for f in report['sources']}
    groups, spans, overlaps = {}, {}, []
    for number, item in enumerate(report['reader_path'], 1):
        name, _, stage = item['proposed_role'].partition(':')
        if not re.fullmatch(r'\w+', name) or stage not in STAGES:
            raise ValueError('expected KEY:stage, e.g. A:result; stages: ' + ', '.join(STAGES))
        if roles[item['source']] == 'author_note':
            raise ValueError('author notes cannot supply a submitted chain link')
        if item['kind'] == 'heading' and stage not in ('question', 'conclusion'):
            raise ValueError('use a passage, not a heading, for ' + stage)
        cells = groups.setdefault(name, {s: [] for s in STAGES})
        quote = item.get('selected_quote', {})
        lo, hi = quote.get('start_char', 0), quote.get('end_char_exclusive', len(item['text']))
        if not visible(item['text'][lo:hi]):
            raise ValueError('select visible source text')
        previous = spans.setdefault(item['id'], [])
        for start, end, other in previous:
            if start < hi and lo < end:
                overlaps.append([other, number])
                if other in cells[stage] and (start, end) == (lo, hi):
                    raise ValueError('duplicate selection within ' + item['proposed_role'])
        previous.append((lo, hi, number))
        cells[stage].append(number)

    report['chains'] = {}
    for name, cells in groups.items():
        missing = [s for s in STAGES if not cells[s]]
        report['chains'][name] = {
            'path_numbers': cells,
            'first_unbound': missing[0] if missing else None,
            'first_unbound_from_conclusion': missing[-1] if missing else None,
        }
    report['overlapping_path_numbers'] = overlaps
    report['scope'] += (' Chain numbers index reader_path from 1. Unbound means not selected, not absent;'
                        ' shared text is not independent evidence. Check scientific fit in both directions.')


def readable(r):
    out=[r['scope']];out.extend(f"{f['source']} ({f['role']}) = {f['file']} | SHA-256 {f['sha256']}" for f in r['sources'])
    if r['reader_question']:out.append('\nReader question: '+r['reader_question'])
    if 'window' in r:
        w=r['window'];out.append(f"Inventory: {w['shown']} shown of {w['matched']} matched, offset {w['offset']}" + (f"; continue with --offset {w['next_offset']}" if w['next_offset'] is not None else ''))
    for p in r['inventory']:
        figs=', '.join(p['figure_mentions'])
        out.append(f"{p['id']} | {p['section']} | {p['location']} | {p['kind']}" + (f' | {figs}' if figs else '')+'\n  '+p.get('excerpt',p.get('text','')))
    for name, chain in r.get('chains', {}).items():
        cells = chain['path_numbers']
        out.append(name + ': ' + ' → '.join(
            stage + ' ' + (','.join(map(str, nums)) or '—') for stage, nums in cells.items()))
        if chain['first_unbound']:
            out.append(f"  First unbound: {chain['first_unbound']}; tracing back from conclusion: {chain['first_unbound_from_conclusion']}")
    if r.get('overlapping_path_numbers'):
        out.append('Review overlapping selections: ' + ', '.join(f'{a}/{b}' for a,b in r['overlapping_path_numbers']))
    for i,p in enumerate(r['reader_path'],1):
        out.append(f"\n{i}. {p['proposed_role']} [{p['id']} | {p['section']} | {p['location']}]\n{p['text']}")
        if 'selected_quote' in p:
            out.append('Exact focus within the passage above: '+p['selected_quote']['literal'])
    for p in r['omitted']:out.append(f"Not read: {p['source']} {p['location']}: {p['omitted']}")
    q=r['order_preview']
    if q:
        out.append(('\nProposed order differs' if q['changed'] else '\nOriginal order retained')+' (no source file changed)\nBefore: '+', '.join(q['original_order']))
        for p in q['proposed_order']:out.append(f"\n[{p['id']} | {p['location']}]\n{p['text']}")
        f=q['literal_figure_table_order']
        if f['changed']:
            out.append('Changed first-mention order in the readable draft (inspect before renumbering): '+', '.join(f['before'])+' → '+', '.join(f['after']))
        elif f['before']:
            out.append('First-mention order unchanged: '+', '.join(f['before']))
        for p in q['reread_after_move']:
            where = ' (outside the reordered span)' if p['outside_order_span'] else ''
            out.append(f"Reread {p['location']} [{p['id']}]{where}: {p['literal']!r} — {p['excerpt']}")
            for stage in ('before', 'after'):
                n = p[stage]
                description = f"{n['location']} [{n['id']}] — {n['excerpt']}" if n else 'no adjacent prose in this readable block'
                out.append(f"  {p['neighbor_direction'].capitalize()} passage {stage}: {description}")
        if q['reread_after_move']:
            out.append("A neighbor changed; only a reader can judge what the phrase refers to.")
        out.append(q['boundary'])
    return '\n'.join(out)


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('manuscript',type=Path);a.add_argument('--notes',type=Path,action='append',default=[])
    a.add_argument('--si',type=Path,action='append',default=[],help='supplied supporting manuscript/document; repeat for separate SI documents, never as author notes')
    a.add_argument('--question')
    a.add_argument('--beat',dest='beats',nargs=2,metavar=('ROLE','ID'),action='append',default=[])
    a.add_argument('--quote',dest='beats',nargs=3,metavar=('ROLE','ID','LITERAL'),action='append',
                   help='choose a unique exact phrase within a pinned passage; keep full context beside it')
    a.add_argument('--chains',action='store_true',
                   help='group --beat/--quote by KEY:stage; stages: ' + ', '.join(STAGES))
    a.add_argument('--order',help='comma-separated, pinned IDs for one contiguous prose span, in proposed order')
    a.add_argument('--full',action='store_true',help='show complete passages in the inventory rather than head/tail excerpts')
    a.add_argument('--section',help='inventory: literal section name, case-insensitive')
    a.add_argument('--find',help='inventory: literal substring in the original text')
    a.add_argument('--offset',type=int,default=0);a.add_argument('--limit',type=int,default=40)
    a.add_argument('--json',action='store_true')
    args=a.parse_args()
    try:
        files,points,omitted=inventory([args.manuscript]+args.notes,args.si)
        r=outline(files,points,omitted,args.question,args.beats,args.order,args.full,args.section,args.find,args.offset,args.limit)
        if args.chains:trace_chains(r)
        print(json.dumps(r,ensure_ascii=False,indent=2) if args.json else readable(r))
    except (ValueError,OSError,zipfile.BadZipFile,ET.ParseError,RuntimeError) as exc:
        print('Storyline preview unavailable: '+str(exc),file=sys.stderr);return 2
    return 0


if __name__=='__main__':
    sys.exit(main())
