#!/usr/bin/env python3
"""Read-only cross-check of explicit revision quotations in a point-by-point response."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import io
import re
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
LIMIT = 16 * 1024 * 1024


def spaces(s):
    """Ignore line wrapping and other whitespace only; retain case, symbols and digits."""
    return " ".join(s.split())


@dataclass
class Source:
    blocks: list
    omitted: int = 0
    headings: dict = field(default_factory=dict)

    def hits(self, quote):
        q = spaces(quote)
        if not q:
            return []
        # Don't find "15 min" inside "115 min", "0.5" inside "10.5", or a word fragment.
        pre = r"(?<![\w.+−-])" if q[0].isdigit() else (r"(?<![A-Za-z0-9_])" if q[0].isascii() and q[0].isalpha() else "")
        post = r"(?![\w.])" if q[-1].isdigit() else (r"(?![A-Za-z0-9_])" if q[-1].isascii() and q[-1].isalpha() else "")
        # A worded quotation may omit its sentence's final stop. Do not match
        # a prefix of 24.5, 24.A or dotted numbering, or loosen bare tokens.
        if q[-1].isdigit() and " " in q and any(ch.isalpha() for ch in q):
            post = r"""(?!\w|\.(?!["'”’)\]]*(?:\s*\Z|\s+[^\W\d_])))"""
        # split/join in spaces() folds exactly the Unicode whitespace matched by
        # \s+. Match the original paragraph instead of copying every paragraph
        # for every quote. Its longest literal word is a necessary cheap filter.
        # Do not locate a different unit/species by dropping an attached script
        # (e.g. cm in cm², or the final O of H₂O). Keep Unicode and Word identical.
        scripts = "⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉⁺⁻₊₋"
        if (q[0].isascii() and q[0].isalnum()) or q[0] in scripts:
            pre += f"(?<![{scripts}])"
        if (q[-1].isascii() and q[-1].isalnum()) or q[-1] in scripts:
            post += f"(?![{scripts}])"
        words = q.split(" ")
        needle = max(words, key=len)
        pattern = re.compile(pre + r"\s+".join(map(re.escape, words)) + post)
        return [loc for loc, txt in self.blocks if needle in txt and pattern.search(txt)]


HEADINGS = {"abstract": "abstract", "introduction": "introduction", "methods": "methods",
            "materials and methods": "methods", "results": "results", "discussion": "discussion",
            "conclusions": "conclusions", "摘要": "abstract", "引言": "introduction", "方法": "methods",
            "材料与方法": "methods", "结果": "results", "讨论": "discussion", "结论": "conclusions"}


# A bibliography title may repeat a reported sentence without placing it in Results.
BIB_HEADING = re.compile(r"(?:(?:\d{1,2}(?:\.\d{1,2}){0,2})[.)、]?\s+)?(?:references|bibliography|reference list|works cited|literature cited|参考文献|引用文献)", re.I)
BIB_TARGET = re.compile(r"\b(?:references|bibliography|works cited|literature cited|reference list) section\b|参考文献(?:部分|章节)", re.I)


def with_headings(blocks, omitted=0, styles=None, table_locs=()):
    # Exact standalone section names or supplied heading styles only. No page/layout inference.
    locs, last = {}, None
    for loc, text in blocks:
        heading = text.strip().lstrip("#").strip().rstrip(":：").casefold()
        section = HEADINGS.get(heading)
        bib = BIB_HEADING.fullmatch(heading)
        if bib: section = "references"
        # Table cells remain searchable passages in the surrounding section. A cell
        # label (even "Results" or a Heading-styled label) is not a document section.
        if loc not in table_locs and (section or (styles and loc in styles) or re.match(r"^#{1,6}\s+",text.strip())):
            last = {"text": text, "location": loc, "recognized_section": section}
        if last:
            locs[loc] = last
    return Source(blocks, omitted, locs)


def source(path, *, docx_bytes=None):
    if docx_bytes is not None and path.suffix.lower() != ".docx":
        raise ValueError("Word package bytes require a DOCX source")
    if path.suffix.lower() in (".txt", ".md"):
        if path.stat().st_size > LIMIT:
            raise ValueError("text source exceeds 16 MiB")
        return with_headings([(f"line {i}", x) for i, x in enumerate(
            path.read_text(encoding="utf-8-sig").splitlines(), 1) if x.strip()])
    if path.suffix.lower() != ".docx":
        raise ValueError("supported inputs: UTF-8 .txt/.md or .docx")
    with zipfile.ZipFile(path if docx_bytes is None else io.BytesIO(docx_bytes)) as z:
        entries = [i for i in z.infolist() if i.filename == "word/document.xml"]
        if len(entries) != 1 or entries[0].file_size > LIMIT:
            raise ValueError("expected one document body XML no larger than 16 MiB")
        raw = z.read(entries[0])
    if re.search(br"<!\s*(?:DOCTYPE|ENTITY)\b", raw, re.I):
        raise ValueError("unsupported XML declarations")
    root = ET.fromstring(raw)
    body = root.find(W + "body")
    if root.tag != W + "document" or body is None:
        raise ValueError("missing Word document body")
    blocks, omitted, styles, table_locs = [], 0, set(), set()
    # Extract common paragraphs and table cells without making hidden, deleted, equation,
    # field-code, rich-script, drawing or alternative content appear as flat prose.
    containers = {W + n for n in ("body", "tbl", "tr", "tc")}
    ignore = {W + n for n in ("sectPr", "tblPr", "tblGrid", "trPr", "tcPr", "bookmarkStart", "bookmarkEnd")}
    unsafe = {W + n for n in ("ins", "del", "moveFrom", "moveTo", "fldChar", "fldSimple",
                               "instrText", "drawing", "pict", "object", "vertAlign", "vanish",
                               "webHidden", "sym", "txbxContent", "sdt", "footnoteReference",
                               "endnoteReference", "numPr", "rPrChange", "pPrChange")}
    count = 0

    def visit(el, in_table=False):
        nonlocal omitted, count
        if el.tag in containers:
            for child in el:
                visit(child, in_table or el.tag == W+"tbl")
        elif el.tag == W + "p":
            count += 1
            if in_table: table_locs.add(f"body paragraph {count}")
            if any(x.tag in unsafe or x.tag.startswith(M) or x.tag.endswith("}AlternateContent") for x in el.iter()):
                omitted += 1
                return
            word_chars = {W+"br":" ", W+"tab":" ", W+"cr":" ", W+"softHyphen":"\u00ad",
                          W+"noBreakHyphen":"\u2011"}
            text = "".join((x.text or "") if x.tag == W+"t" else word_chars[x.tag]
                           for x in el.iter() if x.tag == W+"t" or x.tag in word_chars)
            style = el.find("./" + W+"pPr/" + W+"pStyle")
            if style is not None and re.fullmatch(r"Heading[1-9]", style.get(W+"val", ""), re.I):
                styles.add(f"body paragraph {count}")
            if text.strip():
                blocks.append((f"body paragraph {count}", text))
        elif el.tag not in ignore:
            omitted += 1
    visit(body)
    return with_headings(blocks, omitted, styles, table_locs)


REVIEWER = re.compile(r"^(?:#{1,6}\s*)?(?:(?:Responses?\s+to\s+)?Reviewer|审稿人)\s*#?\s*(\d+)\s*[:：.]?\s*$", re.I)
# An explicitly addressed section closes the old recipient even when the new
# address is collective or outside the supported single-number grammar. Only
# REVIEWER captures an ID. A prose reference elsewhere is not a boundary.
def addressed_section(heading):
    m = re.match(r"^(?:Responses?\s+to\s+(?:the\s+)?)?(?:Reviewers?|Editors?)\b", heading, re.I)
    if not m: return False
    suffix = heading[m.end():].strip().rstrip(".:：")
    tokens = re.split(r"[\s,&:：/()–—-]+", suffix)
    return all(not t or re.fullmatch(r"#?[0-9]+|[A-Z][A-Za-z]*|(?i:and|to)", t) for t in tokens)


COMMENT = re.compile(r"^(?:#{1,6}\s*)?(?:(?:Reviewer|审稿人)\s*#?\s*(\d+)\s*[,，:：./—–\-]\s*)?(?:Comment|Point|意见|问题)\s*#?\s*(\d+(?:\.\d+)*)\s*(?:[:：.)、]\s*(.*)|$)", re.I)
RESPONSE = re.compile(r"^(?:#{1,6}\s*)?(?:Authors?'? response|Response|Reply|作者回复|回复|答复)\s*[:：]\s*(.*)$", re.I)
INLINE = re.compile(r"^(?:#{1,6}\s*)?(?:Reviewer|审稿人)\s*#?\s*(\d+)\s*[:：]\s*(\S.*)$", re.I)
QUOTES = re.compile(r'“([^”\n]+)”|"([^"\n]+)"|「([^」\n]+)」')
DOC = r"(?:revised\s+)?(?:main manuscript|manuscript|main text|supporting information|supplementary information|si)"
TARGET = re.compile(r"\b(" + DOC + r")\b|正文|主文|补充信息|补充材料|附件", re.I)
CUE_EN = re.compile(r"^(?:(?:we (?:have )?(?:revised|updated|changed|rewritten)\b[^:;!?]*\b(?:to (?:read|state|say)|as follows)|we (?:have )?(?:added|inserted)\b[^:;!?]*|(?:the )?" + DOC + r"(?: now)? (?:reads|states)))\s*:\s*$", re.I)
CUE_ZH = re.compile(r"^(?:(?:我们)?(?:已|已经)(?:将|在)?[^。；！？：:]{0,90}(?:改为|修改为|修订为|增加了以下表述|新增了以下表述)|(?:修订后的)(?:主文|正文|补充信息|补充材料)(?:现)?(?:表述|修改|修订)为)\s*[:：]\s*$")
BLOCKED = re.compile(r"\b(?:no|not|never|may|might|could|should|if|propos\w*|intend\w*|plan\w*|instead|unless|except|will|would|original|previous|deleted|removed)\b|不|未|原句|此前|拟|建议|计划|如果|将来|删除", re.I)


def destination(prefix):
    # Require an explicit affirmative completed change and one unambiguous document.
    # Only inspect the immediately preceding sentence; never infer from reviewer text.
    prefix = re.split(r"(?<=[.!?。！？；;])(?:\s+|(?<=[。！？；]))", prefix.strip())[-1].strip()
    if BLOCKED.search(prefix) or not (CUE_EN.fullmatch(prefix) or CUE_ZH.fullmatch(prefix)):
        return None, None
    targets = {("si" if re.search(r"supp|^si$|资料|补充", m.group().lower().removeprefix("revised ")) else "main")
               for m in TARGET.finditer(prefix) if m.group() != "附件"}
    sections = {v for k,v in HEADINGS.items() if re.search((r"\b"+re.escape(k)+r"\b") if k.isascii() else re.escape(k), prefix, re.I)}
    if BIB_TARGET.search(prefix): sections.add("references")
    return (next(iter(targets)) if len(targets) == 1 else None,
            next(iter(sections)) if len(sections) == 1 else None)


def compare(q, target, section, docs):
    before, after = target + "_before", target + "_after"
    other = "si_after" if target == "main" else "main_after"
    hits = {key: src.hits(q) for key, src in docs.items()}
    if after not in docs:
        status = "target_not_supplied"
    elif len(hits[after]) > 1:
        status = "multiple_target_locations"
    elif hits[after]:
        if before not in docs:
            status = "located_no_before_copy"
        elif hits[before]:
            status = "already_in_before"
        elif docs[before].omitted:
            status = "located_before_incomplete"
        else:
            status = "located_after_only"
    elif docs[after].omitted:
        status = "target_text_incomplete"
    elif hits.get(other):
        status = "only_in_other_revised_file"
    else:
        status = "not_located_in_target"
    result = {"quote": q, "target": target, "finding": status,
              "locations": {k: v for k, v in hits.items() if v}}
    if section:
        anchors = {loc: docs[after].headings.get(loc) for loc in hits.get(after, [])}
        labels = [a and a["recognized_section"] for a in anchors.values()]
        result["section_evidence"] = {"named_in_reply": section, "nearest_preceding_heading": anchors,
            "check": ("check_context" if len(labels) != 1 or labels[0] is None else
                      "matching_heading" if labels[0] == section else "different_heading_check_location")}
    return result


# Explicit, non-verbatim assertions are separate from quoted edits. Only two
# narrow types have a comparison rule. Everything else stays manual.
SEC = r"(?P<section>methods|results)"
CTX = r"(?P<context>(?:primary|final) (?:comparison|analysis|cohort))"
NOUN = r"(?P<noun>[a-z]{2,30}s)"
COUNT = re.compile(r"We (?:now )?(?:state|report|specify) in (?:the )?" + SEC +
    r"(?: section)? that (?P<value>[0-9]{1,8}) " + NOUN +
    r" (?:entered|were included in|were used in) the " + CTX +
    r"(?: and (?:describe|discuss|report|list) [^.;!?]+ separately)?[.]?", re.I)
TABLE = re.compile(r"(?:Our|The) (?:revised )?" + SEC +
    r"(?: section)? (?:refers?|refer)(?: readers)? to Table (?P<value>S?[1-9][0-9]{0,3}[a-z]?)[.]?", re.I)
AMBIGUOUS_LIST = re.compile(r"^(?:[-*]\s+)?(?:\(?\d+[.)、]\s+|(?:Comment|Point|意见|问题)\s+\S)", re.I)


def statement_evidence(line, loc, docs):
    evidence = []
    for sentence in re.split(r"(?<=[.!?])\s+", line.strip()):
        cnt, ptr = COUNT.fullmatch(sentence), TABLE.fullmatch(sentence)
        m = cnt or ptr
        if not m or BLOCKED.search(sentence):
            continue
        section, value = m["section"].lower(), m["value"]
        if cnt:
            # Same scientific noun and named set, not any number in the section.
            ctx, noun = map(re.escape, (m["context"], m["noun"]))
            entity = r"(?P<token>[0-9]{1,8}) (?:[a-z-]{2,30} ){0,2}" + noun
            patterns = [
                re.compile(r"We (?:evaluated|compared|examined|included|analyzed|analysed|retained) " +
                           entity + r" (?:in|for) the " + ctx + r"[.]?", re.I),
                re.compile(r"The (?:complete )?" + ctx + r" (?:included|comprised|contained) " +
                           entity + r"(?:; .*|[.]?)", re.I)]
        else:
            patterns = [re.compile(r"\b(?:listed|presented|given|shown|reported|summarized) in Table "
                                   r"(?P<token>S?[1-9][0-9]{0,3}[a-z]?)[.]?$", re.I)]
        rows, unresolved = {}, set()
        for role, src in docs.items():
            if role.startswith("si") and not cnt:
                continue
            entries = []
            for position, para in src.blocks:
                heading = src.headings.get(position) or {}
                if role.startswith("main") and heading.get("recognized_section") != section:
                    continue
                for span in re.split(r"(?<=[.!?])\s+", spaces(para)):
                    # A different number or key elsewhere in this section is not
                    # itself a conflicting claim. Do not select one parseable
                    # source out of competing or qualified candidates.
                    related = (bool(re.search(r"\b"+noun+r"\b",span,re.I) and
                                    re.search(ctx,span,re.I) and re.search(r"\d",span)) if cnt
                               else bool(re.search(r"\bTables?\s+S?\d",span,re.I)))
                    if BLOCKED.search(span) or re.search(r"\b(?:controls?|subset|subgroup|treated|untreated|excluded|only|at least|at most|about|approximately|rather than)\b",span,re.I):
                        if related: unresolved.add(role)
                        continue
                    if ptr and len(re.findall(r"\bTables?\b|\bS[1-9][0-9]*[a-z]?\b",span,re.I)) > 2:
                        unresolved.add(role)
                        continue
                    for pat in patterns:
                        match = pat.fullmatch(span) if cnt else pat.search(span)
                        if match:
                            entries.append({"location":position, "text":span, "token":match["token"]})
                            break
                    else:
                        if related: unresolved.add(role)
            rows[role] = entries
        after = rows.get("main_after", [])
        if "main_after" not in docs or docs["main_after"].omitted or "main_after" in unresolved or len(after) != 1:
            finding = "inspect_scope_or_missing_source"
        elif after[0]["token"].casefold() == value.casefold():
            finding = "matching_source_token"
        else:
            finding = "different_source_token_inspect_scope"
        card = {"kind":"cohort_count" if cnt else "table_pointer", "target":"main", "section":section,
                "letter_location":loc, "statement":sentence, "stated_token":value,
                "finding":finding, "source_evidence":rows}
        if len(after) == 1 and "main_before" in rows:
            card["same_sentence_in_prior_section"] = [
                x["location"] for x in rows["main_before"] if x["text"] == after[0]["text"]]
        if cnt:
            card["alignment"] = {"counted_noun":m["noun"], "named_set":m["context"],
                                 "boundary":"Compare entity modifiers and experimental conditions manually."}
        if unresolved:
            card["unparsed_related_text_in"] = sorted(unresolved)
        evidence.append(card)
    return evidence


def audit(letter, docs, points=()):
    if letter.omitted:
        raise ValueError("response letter has unsupported Word content; supply a clean text copy")
    items, reviewer, item, responding = [], None, None, False
    outside, warnings = 0, []
    for loc, line in letter.blocks:
        line = line.strip()
        # Interpret whole-line Markdown emphasis only for reviewer section labels.
        # Keep actual comments, quoted revisions and locations exactly as supplied.
        heading = re.sub(r"^#{1,6}\s+", "", line)
        wrap = re.fullmatch(r"(\*\*|__)(.+?)\1", heading)
        if wrap: heading = wrap[2].strip()
        r, c, a = REVIEWER.fullmatch(heading), COMMENT.fullmatch(line), RESPONSE.fullmatch(line)
        inline = INLINE.fullmatch(line)
        if r:
            reviewer, item, responding = r[1], None, False
        elif c:
            if item is not None and "inline_response_count" in item and not item["inline_response_count"]:
                item["ambiguous_inline"] = True
            reviewer = c[1] or reviewer
            item = {"reviewer": reviewer, "comment": c[2], "letter_location": loc,
                    "comment_text": c[3] or "", "response": [], "entered_response": False}
            items.append(item)
            responding = False
        elif inline:
            reviewer, responding = inline[1], False
            item = {"reviewer":reviewer, "comment":"unnumbered", "letter_location":loc,
                    "comment_text":inline[2], "response":[], "entered_response":False,
                    "inline_response_count":0,
                    "ambiguous_inline":bool(AMBIGUOUS_LIST.match(inline[2]) or re.search(r"\b(?:Response|Reply)\s*:|回复\s*[:：]",inline[2],re.I))}
            items.append(item)
        elif addressed_section(heading) or re.fullmatch(r"(?:the\s+)?Editors?\s*[:：.]?|Reviewer\s+#?[A-Za-z]+\s*[:：.]?", heading, re.I) or re.match(r"^(?:#{1,6}\s*)?(?:(?:Responses?\s+to\s+)?Reviewer\s+(?:#?\d|[A-Z][:：.]|[A-Z]$)|审稿人\s*\S|(?:Comment|Point|意见|问题)\s*#?\s*\d)", heading, re.I):
            warnings.append({"letter_location":loc, "text":line,
                             "reason":"unsupported point/reviewer heading; inspect following blocks"})
            reviewer, item, responding = None, None, False
        elif a and item is not None:
            if "inline_response_count" in item:
                item["inline_response_count"] += 1
            responding = item["entered_response"] = True
            if a[1]:
                item["response"].append((loc, a[1]))
        elif item is not None:
            if "ambiguous_inline" in item and AMBIGUOUS_LIST.match(line):
                item["ambiguous_inline"] = True
            if responding:
                item["response"].append((loc, line))
            else:
                item["comment_text"] = (item["comment_text"] + " " + line).strip()
        else:
            outside += 1
    if not items:
        raise ValueError("no explicit numbered Comment/Point/意见 and Response/回复 sections found")
    # Resolve identity against the complete letter before limiting evidence searches.
    wanted = set()
    if points:
        counts = Counter((i["reviewer"], i["comment"]) for i in items)
        for reviewer_id, comment_id in points:
            key = (reviewer_id, comment_id)
            if not (re.fullmatch(r"[0-9]+", reviewer_id) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", comment_id)):
                raise ValueError("--point needs one exact numeric reviewer and one numbered comment; no ranges")
            if key in wanted:
                raise ValueError("--point repeats a requested reviewer/comment pair")
            if counts[key] != 1 or counts[None, comment_id]:
                raise ValueError(f"Cannot uniquely select Reviewer {reviewer_id} / Comment {comment_id}: "
                                 f"{counts[key]} exact and {counts[None, comment_id]} unassigned with this number. Inspect the letter.")
            wanted.add(key)
    inline_labels = [i["reviewer"] for i in items if "inline_response_count" in i]
    repeated_inline = {label for label,n in Counter(inline_labels).items() if n > 1}
    seen = set()
    for item in items:
        key = (item["reviewer"], item["comment"])
        if key in seen or not key[0]:
            warnings.append({"letter_location":item["letter_location"], "reason":"duplicate or unassigned reviewer/point label; use location"})
        seen.add(key)
        lines = item.pop("response")
        item["response_text"] = "\n".join(t for _, t in lines)
        item["checks"] = []
        item["unclassified_quotes"] = []
        inline_ambiguous = item.pop("ambiguous_inline", False)
        markers = item.pop("inline_response_count", None)
        if markers is not None and (inline_ambiguous or markers > 1 or item["reviewer"] in repeated_inline):
            warnings.append({"letter_location":item["letter_location"], "reason":"ambiguous unnumbered block; inspect the original response sequence"})
            item["review"] = "manual_block_alignment"
            del item["entered_response"]
            continue
        if wanted and key not in wanted:
            continue  # Never search manuscripts for an unrequested response.
        prev_line = ""
        for loc, line in lines:
            statements = statement_evidence(line, loc, docs)
            if statements:
                item.setdefault("statement_evidence", []).extend(statements)
            end = 0
            for match in QUOTES.finditer(line):
                q = next(v for v in match.groups() if v is not None)
                prefix = line[end:match.start()]
                target, section = destination(prev_line if end == 0 and not prefix.strip() else prefix)
                if target is None or not q.strip():
                    item["unclassified_quotes"].append({"letter_location": loc, "quote": q})
                else:
                    item["checks"].append({"letter_location": loc, **compare(q, target, section, docs)})
                end = match.end()
            prev_line = line if line.rstrip().endswith((":", "：")) else ""
        item["review"] = ("missing_response" if not lines else
                          "check_quotations_and_answer" if item["checks"] else "manual_answer_review")
        if item["review"] == "manual_answer_review":
            start, end = lines[0][0], lines[-1][0]
            item["response_location"] = start if start == end else f"{start} – {end}"
        del item["entered_response"]
    point_count = len(items)
    if wanted:
        items = [i for i in items if (i["reviewer"], i["comment"]) in wanted]
    statement_note = ("Separately: explicit unquoted count/table assertions compared with scoped source tokens; "
                      if any(i.get("statement_evidence") for i in items) else "")
    report = {"scope": statement_note + "literal body-text quotation locations only; not scientific adequacy, "
            "journal compliance, correct paragraph placement or proof of an edit at that location",
            "unassigned_letter_blocks": outside, "letter_warnings": warnings, "omitted_blocks": {k:v.omitted for k,v in docs.items()},
            "items": items}
    if wanted:
        report["selection"] = {"requested": [list(k) for k in points],
                               "other_letter_items_not_checked": point_count - len(items)}
    return report


def readable(report):
    out = [report["scope"], ""]
    if "selection" in report:
        out.append(f"Selected numbered points only; {report['selection']['other_letter_items_not_checked']} other letter items not checked.")
    for item in report["items"]:
        out += [f"Reviewer {item['reviewer'] or '?'} / Comment {item['comment']} ({item['letter_location']})",
                item["comment_text"], "Response: " + (item["response_text"] or "[empty]"), item["review"]]
        for c in item["checks"]:
            out.append(f"  {c['target']} | {c['finding']} | “{c['quote']}”")
            out.extend(f"    {k}: {', '.join(v)}" for k, v in c["locations"].items())
            if "section_evidence" in c:
                se = c["section_evidence"]
                out.append(f"    section ({se['named_in_reply']}): {se['check']}")
                out.extend(f"      {loc}: {a['text']} ({a['location']})" for loc,a in se["nearest_preceding_heading"].items() if a)
        for c in item.get("statement_evidence", []):
            out.append(f"  Unquoted {c['kind']} ({c['letter_location']}): {c['statement']}")
            out.append(f"    {c['section']}: {c['finding']}; compare wording, not scientific validity")
            for role, entries in c["source_evidence"].items():
                out.extend(f"    {role} {e['location']}: {e['text']}" for e in entries)
        for q in item["unclassified_quotes"]:
            out.append(f"  manual quotation check ({q['letter_location']}): “{q['quote']}”")
        out.append("")
    for warning in report["letter_warnings"]:
        out.append(f"Letter structure ({warning['letter_location']}): {warning['reason']}")
    if any(report["omitted_blocks"].values()):
        out += ["Unexamined blocks: " + str(report["omitted_blocks"])]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("letter", type=Path)
    for key in ("main-after", "main-before", "si-after", "si-before"):
        parser.add_argument("--" + key, type=Path)
    parser.add_argument("--point", nargs=2, action="append", metavar=("REVIEWER","COMMENT"),
                        help="Inspect only this exact numbered pair; repeat for another. Default: all points.")
    parser.add_argument("--json", action="store_true", help="machine-readable report; default is text")
    args = parser.parse_args()
    try:
        docs = {k: source(v) for k,v in vars(args).items() if k not in ("json","letter","point") and v}
        if not any(k.endswith("_after") for k in docs):
            raise ValueError("a revised manuscript or SI is required")
        if any(k.endswith("_before") and k.replace("_before","_after") not in docs for k in docs):
            raise ValueError("a before copy needs its matching after file")
        report = audit(source(args.letter), docs, args.point)
        print(json.dumps(report, ensure_ascii=True, indent=2) if args.json else readable(report))
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        print(f"Response audit unavailable: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
