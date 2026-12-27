#!/usr/bin/env python3
"""Read-only inventory of explicitly numbered figure/table declarations and mentions."""
import argparse
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

# Intentionally not a general citation/semantic parser. No inferred numbering.
KIND = re.compile(r"(?<![A-Za-z0-9_])(?:(?P<supp>supplementary|supplemental|supporting(?: information)?|SI|补充(?:材料)?|附)\s*)?(?P<kind>(?:figures?|figs?\.?|tables?)(?![A-Za-z])|图|表)\s*", re.I)
ID = re.compile(r"(?P<s>S\s*)?(?P<n>[1-9][0-9]{0,5})(?P<panel>[A-Za-z](?![A-Za-z])|\s*\([A-Za-z]\))?(?![A-Za-z0-9_])", re.I)
MORE = re.compile(r"^\s*(?:[-–—~/至到]\s*(?:[Ss]?[0-9]|[a-zA-Z]\b|[（(]|\bFig(?:ure)?\b|图|表)|[.．][0-9]|(?:,|，|、|\band\b|和|与|及)\s*(?:[Ss]?[0-9]|\(?[A-Za-z]\)?(?![A-Za-z])))", re.I)
EXTERNAL_AFTER = re.compile(r"\s*(?:(?:in|of|from)\s+(?:Ref(?:erence)?\.?\s*\d|the cited|[A-Za-z-]+ et al\.)|(?:见|引自)文献\s*(?:\[|\d))", re.I)
EXTERNAL_BEFORE = re.compile(r"(?:extended data|appendix|scheme|附录|(?:原文|文献)\s*\d*\s*(?:的|中)?|(?:ref(?:erence)?\.?\s*\d+|et al\.?['’]?s?)\s*[:,]?)\s*$", re.I)
# Explicit numeric intervals only. Do not treat a singular chapter-style '图2-4'
# as a list; no guessing the second namespace, panel range or typed-list tail.
RANGE_END = re.compile(r"^\s*(?P<sep>[–—-]|(?:to\b)|至|到)\s*(?:(?P<s>S)\s*)?(?P<n>[1-9][0-9]{0,5})(?![A-Za-z0-9_]|[.．][0-9]|\s*\([A-Za-z]\))", re.I)
EXPLICIT_END = re.compile(r"^\s*[–—-]\s*(?:supplementary\s+|附|补充)?(?:fig(?:ure)?s?\.?|tables?|图|表)\s*S?\s*[0-9]+", re.I)
MAIN_BEFORE = re.compile(r"(?:\bmain(?:[- ](?:text|article|paper|manuscript))?|正文(?:中的?|的)?|主文(?:中的?|的)?)\s*$",re.I)
MAIN_AFTER = re.compile(r"^\s*(?:(?:in|of)\s+(?:the\s+)?main[- ](?:text|article|paper|manuscript)\b|[（(]\s*(?:正文|主文|main[- ]text)\s*[)）])",re.I)
MAIN_CONTEXT = re.compile(r"\b(?:in|of)\s+the main[- ](?:text|article|paper|manuscript)\s*$", re.I)
CONTRAST = re.compile(r"\b(?:not|unlike|rather|whereas|versus|compared|reported|discussed|value taken|compare[ds]?)\b|但|而非|不同于", re.I)
POSITIONAL = re.compile(r"\b(?:the\s+)?(?:preceding|previous|following|adjacent)\s+(?:figure|panel|table)\b|(?:上|下)(?:一幅图|一面板|一个面板|图所示)", re.I)
# A short explicit list is one callout with several independent labels. Unlike
# a panel list or an ambiguous hyphen, no unstated number may be invented.
LIST_SEP = re.compile(r"^\s*(?P<separator>[,，、]\s*(?:(?:and\b|和|与|及)\s*)?|(?:and\b|和|与|及)\s+|[和与及])\s*", re.I)
LIST_ID = re.compile(r"(?P<s>S\s*)?(?P<n>[1-9][0-9]{0,5})(?![A-Za-z0-9_]|[.．][0-9]|\s*[（(]\s*[A-Za-z]\s*[)）])", re.I)
LIST_QUANTITY_TAIL = re.compile(r"^\s+(?:samples?|specimens?|replicates?|times?|hours?|minutes?|seconds?|days?|[muµμ]m|nm|mV|V|mA|Hz|kHz|mol|mm|cm|mg|kg|ppm|percent)\b|^\s*%",re.I)

MAX_RANGE = 32
MAX_OMITTED_LOCATIONS = 64
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
LIMIT = 16 * 1024 * 1024


def text_rows(path, data):
    if path.suffix.lower() != ".docx":
        if path.suffix.lower() not in {".txt", ".md", ".markdown"}:
            raise ValueError("supported formats: UTF-8 text/Markdown or ordinary DOCX")
        body = data.decode("utf-8-sig")
        if "\0" in body:
            raise ValueError("binary or non-UTF-8 text")
        fence = None
        rows = []
        for i, line in enumerate(body.splitlines(), 1):
            marker = re.match(r"^\s*(" + chr(96) + r"{3,}|~{3,})", line)
            if path.suffix.lower() != ".txt" and marker:
                sym = marker[1]
                if not fence:
                    fence = sym
                elif sym[0] == fence[0] and len(sym) >= len(fence):
                    fence = None
                continue
            if not fence:
                rows.append((f"line {i}", line))
        return rows, [], []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        info = z.getinfo("word/document.xml")
        if info.file_size > LIMIT:
            raise ValueError("document.xml too large for bounded text review")
        xml = z.read(info)
    if b"\0" in xml or re.search(br"<!\s*(DOCTYPE|ENTITY)", xml, re.I):
        raise ValueError("unsupported XML declarations")
    root = ET.fromstring(xml)
    body = root.find(W + "body")
    if body is None:
        raise ValueError("ordinary Word document body not found")
    rows, omitted, locations = [], defaultdict(int), []
    paragraph = 0
    def omit(reason, location, detail):
        omitted[reason] += 1
        if len(locations)<MAX_OMITTED_LOCATIONS:
            locations.append({"location":location,"reason":reason,"detail":detail})
    complex_tags={W+tag for tag in ("drawing","pict","object","txbxContent","del","ins","sdt","moveFrom","moveTo","fldChar","fldSimple","instrText")}
    fields={W+tag for tag in ("fldChar","fldSimple","instrText")}
    revisions={W+tag for tag in ("del","ins","moveFrom","moveTo")}
    drawings={W+tag for tag in ("drawing","pict","object","txbxContent")}
    for block,node in enumerate(body,1):
        if node.tag != W + "p":
            if node.tag != W + "sectPr":
                # Locators explicitly distinguish table/other top-level body
                # blocks from direct paragraphs used by a native Word audit.
                kind=node.tag[len(W):] if node.tag.startswith(W) else "other"
                omit("nonparagraph_body_blocks",f"body block {block}",f"Word body block ({kind}); text not inspected")
            continue
        paragraph += 1
        loc=f"body paragraph {paragraph}"
        # Skip mixed paragraphs as a whole rather than joining across omitted
        # content. Surface the physical location and type of boundary, never
        # promote cached field results or tracked text to verified labels.
        tags={e.tag for e in node.iter()}
        if tags & complex_tags:
            causes=[]
            if tags&fields:causes.append("native field markup; use a native field reader if needed")
            if tags&revisions:causes.append("tracked revision markup")
            if tags&drawings:causes.append("drawing/object/text box")
            if W+"sdt" in tags:causes.append("content control")
            omit("complex_or_field_paragraphs",loc,"; ".join(causes))
            continue
        runs = list(node)
        if any(ch.tag not in {W+"r", W+"pPr", W+"hyperlink", W+"bookmarkStart", W+"bookmarkEnd",
                              W+"proofErr", W+"commentRangeStart", W+"commentRangeEnd"} for ch in runs):
            omit("other_complex_paragraphs",loc,"unsupported inline markup")
            continue
        txt = "".join(el.text or "" if el.tag == W+"t" else " " for el in node.iter()
                      if el.tag in {W+"t", W+"tab", W+"br", W+"cr"})
        rows.append((loc, txt))
    return rows, [f"{k}: {v}" for k, v in sorted(omitted.items())], locations


def display(key):
    return f"{key[0]} {key[1]}{key[2]}"



# Only a complete, explicit parenthesized panel list or ascending range.
# Record letters, not an inferred number or a claim about actual artwork.
def explicit_panels(after):
    m = re.match(r"^\s*\(([^()]{3,80})\)", after)
    if not m: return None
    tokens=m[1].lower().strip()
    if re.fullmatch(r"[a-z](?:\s*,\s*[a-z])+",tokens):
        letters=[p.strip() for p in tokens.split(",")]
    elif (bounds:=re.fullmatch(r"([a-z])\s*[-–—]\s*([a-z])",tokens)) and bounds[1]<bounds[2]:
        letters=[chr(i) for i in range(ord(bounds[1]),ord(bounds[2])+1)]
    else: return None
    if len(set(letters))!=len(letters): return None
    return m,letters


def caption_panels(after):
    # A compact title followed by a full stop is allowed, but do not harvest
    # ordered items embedded in explanatory prose ("assumes: (a) ...").
    body=after.strip()
    if not body or body[0] not in ".:：。–—": return []
    body=body[1:].strip().replace("（","(").replace("）",")")
    if body.count("(")!=body.count(")"): return []
    at=body.find("(")
    if at<0: return []
    title=body[:at].strip()
    if title and not re.fullmatch(r"[^.:;。；：()]{1,120}[.。]",title): return []
    marks=[]
    for m in re.finditer(r"\(([^()\n]*)\)",body):
        tag=m[1].strip()
        # A mixed group is not a single labelled caption clause. A plain
        # parenthetical unit need not be an additional label.
        if not re.fullmatch(r"[A-Za-z]",tag):
            if re.match(r"^[A-Za-z]\s*(?:[,/&;–—-]|and\b|to\b)",tag,re.I): return []
            continue
        previous=m.start()-1
        while previous>=0 and body[previous].isspace(): previous-=1
        if ((previous>=0 and body[previous] not in ".;。；")
                or not re.compile(r"\s+[^\s(]").match(body,m.end())
                or len(marks)>=26 or tag.lower()!=chr(97+len(marks))): return []
        marks.append(tag.lower())
    return marks if len(marks)>=2 else []


def explicit_list(after, first, marker, plural):
    """Bind only a same-namespace list of explicit whole parent labels.

    None means this is not a recognised list start. An issue result prevents
    partial resolution of a mixed, decimal, panel or truncated list.
    """
    first_sep=LIST_SEP.match(after)
    chinese=marker["kind"] in {"图","表"}
    if not first_sep or not (plural or chinese and "、" in first_sep["separator"]):
        return None
    # A comma before prose ('Figures 3, although ...') is not a list.
    first_tail=after[first_sep.end():]
    if not re.match(r"(?:S\s*)?\d",first_tail,re.I):
        return None
    issue={"issue":True}
    family="S" if marker["supp"] or first["s"] else ""
    if first["panel"]:return issue
    items=[first["n"]];offset=0;conjunction=False
    while (sep:=LIST_SEP.match(after[offset:])):
        remaining=after[offset+sep.end():]
        num=LIST_ID.match(remaining)
        if not num:
            # A following typed, separately numbered object remains a separate
            # mention. A digit-like or panel-looking member is not ignored.
            if re.match(r"(?:S\s*)?\d|\(?[A-Za-z]\)?(?:[ ,，、。.;；]|$)",remaining,re.I):
                return issue
            break
        next_family="S" if marker["supp"] or num["s"] else ""
        if conjunction or next_family!=family or num["n"] in items or len(items)>=MAX_RANGE:
            return issue
        items.append(num["n"])
        offset+=sep.end()+num.end()
        conjunction=bool(re.search(r"and|和|与|及",sep["separator"],re.I))
    if len(items)<2:return issue
    rest=after[offset:]
    if MORE.match(rest) or RANGE_END.match(rest) or EXPLICIT_END.match(rest) or LIST_QUANTITY_TAIL.match(rest):
        return issue
    if rest.lstrip().startswith(("(", "（")):return issue
    # English two-object comma lists without a conjunction are easy to confuse
    # with a following quantity. Require 'and' or a complete list delimiter.
    if not chinese and len(items)==2 and not conjunction and rest.strip() and not re.match(r"^\s*[.;。；!?！？]",rest):
        return issue
    return {"numbers":items,"end":offset,"rest":rest}


def inventory(pairs, *, read_input=None):
    files, findings, mentions, context_notes = [], [], [], []
    declarations = defaultdict(list)
    seen = set()
    for role, file in pairs:
        path = Path(file)
        item = {"role": role, "file": str(file)}
        files.append(item)
        try:
            physical = path.resolve(strict=True)
            stat = physical.stat()
            identity = (stat.st_dev, stat.st_ino)
            if identity in seen:
                raise ValueError("same physical input supplied twice; use it once")
            seen.add(identity)
            if not physical.is_file() or stat.st_size > LIMIT:
                raise ValueError("expected a regular file <=16 MiB")
            data = physical.read_bytes() if read_input is None else read_input(path, physical, stat)
            item["sha256"] = hashlib.sha256(data).hexdigest()
            rows, omitted, omitted_locations = text_rows(path, data)
        except (OSError, ValueError, KeyError, ET.ParseError, zipfile.BadZipFile, RuntimeError) as exc:
            findings.append({**item, "code":"input_error", "detail":str(exc)})
            continue
        item["readable_lines_or_paragraphs"] = len(rows)
        if omitted:
            item["omitted"] = omitted
            total=sum(int(x.rsplit(": ",1)[1]) for x in omitted)
            findings.append({"code":"limited_docx_coverage","file":str(file),"detail":"; ".join(omitted),
                             "locations":[{"file":str(file),**loc} for loc in omitted_locations],
                             "unlisted_locations":total-len(omitted_locations)})
        for row_index,(loc,raw) in enumerate(rows):
            # Recognize common headings/emphasis, preserve the original line for evidence.
            line = re.sub(r"^\s*#{1,6}\s+", "", raw).strip()
            line = line.replace("**", "").replace("__", "")
            for cue in POSITIONAL.finditer(line):
                context_notes.append({"code":"positional_reference","file":str(file),"location":loc,
                                      "cue":cue[0],"detail":"Check the layout; no numbered target inferred."})
            skip_to = 0
            for m in KIND.finditer(line):
                if m.start() < skip_to:
                    continue
                tail = line[m.end():]
                num = ID.match(tail)
                if not num:
                    # Ordinary lexical uses ('table salt', '图像') are not figure references.
                    if re.match(r"(?:[A-Za-z]?\.?\d|[IVX]+\b|[一二三四五六七八九十]+[：:。、])", tail, re.I):
                        findings.append({"code":"unparsed_number","file":str(file),"location":loc,"excerpt":raw.strip()[:240]})
                    continue
                k = m["kind"].rstrip(".").lower()
                k = "Table" if k.startswith("tab") or k == "表" else "Figure"
                family = "S" if m["supp"] or num["s"] else ""
                key = (k, family, num["n"])
                after, before = tail[num.end():], line[:m.start()]
                start, end = m.start(), m.end()+num.end()
                excerpt = line if len(line)<=240 else ("…" if start>80 else "") + line[max(0,start-80):end+100] + ("…" if len(line)>end+100 else "")
                hit = {"file":str(file),"location":loc,"label":display(key),"excerpt":excerpt}
                if num["panel"]:
                    hit["panel_text"] = num["panel"].strip()
                grouped=explicit_panels(after) if k=="Figure" and not num["panel"] else None
                if grouped:
                    sequence,letters=grouped
                    hit.update(panel_text=sequence[0].strip(),requested_panels=letters)
                    after=after[sequence.end():];end+=sequence.end()
                    if (MORE.match(after) or RANGE_END.match(after) or EXPLICIT_END.match(after) or
                            after.lstrip().startswith(("(", "（")) or (after and (after[0].isascii() and after[0].isalnum() or after[0]=="_"))):
                        findings.append({**hit,"code":"group_or_compound_label"})
                        continue
                if EXTERNAL_BEFORE.search(before) or EXTERNAL_AFTER.match(after):
                    findings.append({**hit,"code":"other_or_external_namespace"})
                    continue
                plural = bool(re.fullmatch(r"figures|figs\.?|tables",m["kind"],re.I))
                interval = RANGE_END.match(after)
                explicit = EXPLICIT_END.match(after)
                main_here = bool(MAIN_BEFORE.search(before) or MAIN_AFTER.match(after))
                # One local, noncontrastive clause may explicitly place an unqualified
                # SI mention in the main article. Never carry a cue across another
                # numbered object, a sentence or a contrast. Report the lexical basis.
                clause = re.split(r"[;；。!?！？]|\.(?:\s|$)",after,maxsplit=1)[0]
                if (role=="si" and not family and not main_here and len(clause)<=120
                        and MAIN_CONTEXT.search(clause) and not CONTRAST.search(clause)
                        and not any(ID.match(clause[z.end():]) for z in KIND.finditer(clause))):
                    main_here=True
                    hit["namespace_basis"]="single_mention_clause_names_main_article"
                if explicit:
                    skip_to = end + explicit.end()
                    findings.append({**hit,"code":"group_or_compound_label"})
                    continue
                if interval:
                    # Qualifying the whole group ('Supplementary Figures 2–4') differs
                    # from relying on a silent prefix for its endpoint ('Figs. S2–4').
                    fam2 = "S" if m["supp"] or interval["s"] else ""
                    lo,hi=int(num["n"]),int(interval["n"])
                    evidence_of_range = plural or interval["sep"].lower() in {"to","至","到"} or (family and interval["s"])
                    rest=after[interval.end():]
                    if EXTERNAL_AFTER.match(rest):
                        findings.append({**hit,"code":"other_or_external_namespace"})
                        continue
                    if (not evidence_of_range or family!=fam2 or num["panel"] or not 0 < hi-lo < MAX_RANGE
                            or MORE.match(rest) or rest.lstrip().startswith(("(", "（"))):
                        findings.append({**hit,"code":"group_or_compound_label"})
                        continue
                    if role=="si" and not family and not (main_here or MAIN_AFTER.match(rest)):
                        findings.append({**hit,"code":"unqualified_number_in_si"})
                        continue
                    for j in range(lo, hi+1):
                        member=(k,family,str(j))
                        mentions.append((member,{**hit,"label":display(member),"via_range":line[m.start():end+interval.end()]}))
                    continue
                listed=explicit_list(after,num,m,plural)
                if listed:
                    if listed.get("issue"):
                        findings.append({**hit,"code":"group_or_compound_label"})
                        continue
                    rest=listed["rest"]
                    if EXTERNAL_AFTER.match(rest):
                        findings.append({**hit,"code":"other_or_external_namespace"})
                        continue
                    if role=="si" and not family and not (main_here or MAIN_AFTER.match(rest)):
                        findings.append({**hit,"code":"unqualified_number_in_si"})
                        continue
                    # A bare group heading can declare panels or a shared caption,
                    # neither of which is a proven parent reference.
                    if not before.strip() and (not rest.strip() or re.match(r"^\s*(?:[:：。]|[.](?=\s|$)|[–—](?=\s|$))",rest)):
                        findings.append({**hit,"code":"group_or_compound_label"})
                        continue
                    for n in listed["numbers"]:
                        member=(k,family,n)
                        mentions.append((member,{**hit,"label":display(member),"via_list":line[m.start():end+listed["end"]]}))
                    continue
                if MORE.match(after) or re.match(r"^\s*[(（]\s*[a-z]\s*(?:[-–—,/&;，、]|and\b|to\b)", after, re.I) or plural:
                    findings.append({**hit,"code":"group_or_compound_label"})
                    continue
                if role == "si" and not family and not main_here:
                    findings.append({**hit,"code":"unqualified_number_in_si"})
                    continue
                # An explicit caption-style delimiter or standalone label, at line/paragraph start.
                at_start = not before.strip()
                caption_head = at_start and (not after.strip() or re.match(r"^\s*(?:[：:。]|[.](?=\s|$)|[–—](?=\s|$))", after))
                if caption_head and (num["panel"] or grouped):
                    findings.append({**hit,"code":"panel_declaration_requires_review"})
                elif caption_head:
                    panels=caption_panels(after) if k=="Figure" else []
                    if panels:
                        # A following panel-labelled paragraph can continue this
                        # caption. Don't report a partial first paragraph as complete.
                        following=next((rows[i][1].lstrip() for i in range(row_index+1,len(rows)) if rows[i][1].strip()),"")
                        if not re.match(r"^[(（]\s*[A-Za-z](?=[)）\s,/&;–—-])",following):
                            hit["caption_panels"]=panels
                    declarations[key].append(hit)
                else:
                    mentions.append((key, hit))
    found = []
    for key, hits in declarations.items():
        if len(hits)>1:
            findings.append({"code":"multiple_declarations","label":display(key),"locations":hits})
    for key, hit in mentions:
        targets = declarations.get(key, ())
        if len(targets) == 1:
            if "requested_panels" in hit:
                cap=targets[0]; declared=cap.get("caption_panels",[])
                target={k:cap[k] for k in ("file","location")}
                if not declared:
                    findings.append({**hit,"code":"panel_inventory_unavailable","locations":[hit,cap]})
                elif any(panel not in declared for panel in hit["requested_panels"]):
                    missing=[panel for panel in hit["requested_panels"] if panel not in declared]
                    findings.append({**hit,"code":"panel_label_not_in_caption","missing_panels":missing,
                                     "caption_panels":declared,"detail":"Requested "+", ".join(missing)+" not among explicit labels in this caption paragraph; inspect the full caption, artwork and source claim.",
                                     "locations":[hit,cap]})
                else:
                    found.append({**hit,"target":target,"caption_panels":declared,"scope":"caption_panel_labels_only"})
                continue
            found.append({**hit,"target":{k:targets[0][k] for k in ("file","location")},
                          "scope":"parent_only" if "panel_text" in hit else "label_only"})
        else:
            issue = {**hit,"code":"ambiguous_target" if targets else "no_declaration_in_supplied_text"}
            if not targets:
                others = [display(t) for t in declarations if t[2]==key[2] and t!=key]
                if others:
                    issue["other_labels_same_number"] = others
            findings.append(issue)
    if not found and not mentions:
        findings.append({"code":"no_checkable_mentions"})
    called = {key for key,_ in mentions}
    uncalled = [v for key,rows in declarations.items() if key not in called for v in rows]
    classes = {}
    for issue in findings:
        code=issue["code"]
        category=("input_error" if code=="input_error" else "located_label_issue" if code in
                  {"multiple_declarations","ambiguous_target","no_declaration_in_supplied_text","panel_label_not_in_caption"} else "manual_review")
        classes[category]=classes.get(category,0)+1
    return {"status":"input_error" if any(v["code"]=="input_error" for v in findings) else
            "review_required" if findings else "no_link_issue_in_scope","files":files,
            "declarations":[v for group in declarations.values() for v in group],
            "linked_mentions":found,"findings":findings,"counts_by_class":classes,
            "uncalled_declarations_in_scope":uncalled,"context_notes":context_notes,
            "scope":"Explicit text labels only. Parent links do not verify panels. Explicit panel/caption label matches do not verify panel contents, data, actual objects, rendered appearance or scientific support."}


def as_text(r):
    print(r["status"])
    print(f"Declarations: {len(r['declarations'])}; linked mentions: {len(r['linked_mentions'])}; findings: {len(r['findings'])}.")
    for item in r["findings"]:
        print("-",item["code"],item.get("label",""),item.get("file",""),item.get("location",""),item.get("detail",""))
        if "excerpt" in item: print(" ",item["excerpt"])
        if item.get("other_labels_same_number"): print("  Other identifiers (not replacements):",", ".join(item["other_labels_same_number"]))
        positions=item.get("locations",[])
        if item["code"]=="limited_docx_coverage":
            for q in positions[:3]:print(" ",q["file"],q["location"],q["detail"])
            remaining=len(positions)-3+item.get("unlisted_locations",0)
            if remaining>0:print(f"  {remaining} additional omitted locations; JSON records up to {MAX_OMITTED_LOCATIONS} per input.")
        else:
            for q in positions:print(" ",q["file"],q["location"],q.get("excerpt",""))
    for q in r["linked_mentions"][:3]:
        t=q["target"]
        print("+",q["label"],q["file"],q["location"],"->",t["file"],t["location"],q["scope"])
    remaining = max(0,len(r["linked_mentions"])-3)
    if remaining: print(f"... {remaining} further resolved mention(s); use --json for all locations.")
    if r["uncalled_declarations_in_scope"]:
        print("Uncalled in supplied, parsed text (not errors):",", ".join(dict.fromkeys(v["label"] for v in r["uncalled_declarations_in_scope"])))
    for v in r["context_notes"]:
        print("?",v["file"],v["location"],v["cue"],v["detail"])
    if r["counts_by_class"]: print("Finding classes:",r["counts_by_class"])
    print(r["scope"])


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for opt in ("main","si","captions"):
        p.add_argument("--"+opt,action="append",metavar="FILE",default=[],help="repeat for each authorized input")
    p.add_argument("--json",action="store_true",help="emit machine-readable locations and findings")
    a=p.parse_args(argv)
    inputs=[(role,f) for role in ("main","si","captions") for f in getattr(a,role)]
    if not inputs: p.error("supply --main, --si or --captions FILE")
    r=inventory(inputs)
    if a.json:
        print(json.dumps(r,ensure_ascii=not sys.stdout.encoding or sys.stdout.encoding.lower().replace("-","")!="utf8",indent=2))
    else: as_text(r)
    return 3 if r["status"]=="input_error" else 2 if r["status"]=="review_required" else 0


if __name__=="__main__":
    raise SystemExit(main())
