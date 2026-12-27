#!/usr/bin/env python3
"""Read-only cross-check of explicit revision quotations in a point-by-point response."""
from __future__ import annotations

import argparse
import json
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
        pattern = re.compile(pre + re.escape(q) + post)
        return [loc for loc, txt in self.blocks if pattern.search(spaces(txt))]


HEADINGS = {"abstract": "abstract", "introduction": "introduction", "methods": "methods",
            "materials and methods": "methods", "results": "results", "discussion": "discussion",
            "conclusions": "conclusions", "摘要": "abstract", "引言": "introduction", "方法": "methods",
            "材料与方法": "methods", "结果": "results", "讨论": "discussion", "结论": "conclusions"}


def with_headings(blocks, omitted=0, styles=None):
    # Exact standalone section names or supplied heading styles only. No page/layout inference.
    locs, last = {}, None
    for loc, text in blocks:
        heading = text.strip().lstrip("#").strip().rstrip(":：").casefold()
        if heading in HEADINGS or (styles and loc in styles):
            last = {"text": text, "location": loc, "recognized_section": HEADINGS.get(heading)}
        if last:
            locs[loc] = last
    return Source(blocks, omitted, locs)


def source(path):
    if path.suffix.lower() in (".txt", ".md"):
        if path.stat().st_size > LIMIT:
            raise ValueError("text source exceeds 16 MiB")
        return with_headings([(f"line {i}", x) for i, x in enumerate(
            path.read_text(encoding="utf-8-sig").splitlines(), 1) if x.strip()])
    if path.suffix.lower() != ".docx":
        raise ValueError("supported inputs: UTF-8 .txt/.md or .docx")
    with zipfile.ZipFile(path) as z:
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
    blocks, omitted, styles = [], 0, set()
    # Extract common paragraphs and table cells without making hidden, deleted, equation,
    # field-code, rich-script, drawing or alternative content appear as flat prose.
    containers = {W + n for n in ("body", "tbl", "tr", "tc")}
    ignore = {W + n for n in ("sectPr", "tblPr", "tblGrid", "trPr", "tcPr", "bookmarkStart", "bookmarkEnd")}
    unsafe = {W + n for n in ("ins", "del", "moveFrom", "moveTo", "fldChar", "fldSimple",
                               "instrText", "drawing", "pict", "object", "vertAlign", "vanish",
                               "webHidden", "sym", "txbxContent", "sdt", "footnoteReference",
                               "endnoteReference", "numPr", "rPrChange", "pPrChange")}
    count = 0

    def visit(el):
        nonlocal omitted, count
        if el.tag in containers:
            for child in el:
                visit(child)
        elif el.tag == W + "p":
            count += 1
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
    return with_headings(blocks, omitted, styles)


REVIEWER = re.compile(r"^(?:#{1,6}\s*)?(?:Reviewer|审稿人)\s*#?\s*(\d+)\s*[:：.]?\s*$", re.I)
COMMENT = re.compile(r"^(?:#{1,6}\s*)?(?:(?:Reviewer|审稿人)\s*#?\s*(\d+)\s*[,，:：./—–\-]\s*)?(?:Comment|Point|意见|问题)\s*#?\s*(\d+(?:\.\d+)*)\s*(?:[:：.)、]\s*(.*)|$)", re.I)
RESPONSE = re.compile(r"^(?:#{1,6}\s*)?(?:Authors?'? response|Response|Reply|作者回复|回复|答复)\s*[:：]\s*(.*)$", re.I)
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


def audit(letter, docs):
    if letter.omitted:
        raise ValueError("response letter has unsupported Word content; supply a clean text copy")
    items, reviewer, item, responding = [], None, None, False
    outside, warnings = 0, []
    for loc, line in letter.blocks:
        line = line.strip()
        r, c, a = REVIEWER.fullmatch(line), COMMENT.fullmatch(line), RESPONSE.fullmatch(line)
        if r:
            reviewer, item, responding = r[1], None, False
        elif c:
            reviewer = c[1] or reviewer
            item = {"reviewer": reviewer, "comment": c[2], "letter_location": loc,
                    "comment_text": c[3] or "", "response": [], "entered_response": False}
            items.append(item)
            responding = False
        elif re.match(r"^(?:#{1,6}\s*)?(?:Reviewer\s+(?:#?\d|[A-Z][:：.]|[A-Z]$)|审稿人\s*\S|(?:Comment|Point|意见|问题)\s*#?\s*\d)", line, re.I):
            warnings.append({"letter_location":loc, "text":line,
                             "reason":"unsupported point/reviewer heading; inspect following blocks"})
            reviewer, item, responding = None, None, False
        elif a and item is not None:
            responding = item["entered_response"] = True
            if a[1]:
                item["response"].append((loc, a[1]))
        elif item is not None:
            if responding:
                item["response"].append((loc, line))
            else:
                item["comment_text"] = (item["comment_text"] + " " + line).strip()
        else:
            outside += 1
    if not items:
        raise ValueError("no explicit numbered Comment/Point/意见 and Response/回复 sections found")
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
        prev_line = ""
        for loc, line in lines:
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
        del item["entered_response"]
    return {"scope": "literal body-text quotation locations only; not scientific adequacy, "
            "journal compliance, correct paragraph placement or proof of an edit at that location",
            "unassigned_letter_blocks": outside, "letter_warnings": warnings, "omitted_blocks": {k:v.omitted for k,v in docs.items()},
            "items": items}


def readable(report):
    out = [report["scope"], ""]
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
    parser.add_argument("--json", action="store_true", help="machine-readable report; default is text")
    args = parser.parse_args()
    try:
        docs = {k: source(v) for k,v in vars(args).items() if k not in ("json","letter") and v}
        if not any(k.endswith("_after") for k in docs):
            raise ValueError("a revised manuscript or SI is required")
        if any(k.endswith("_before") and k.replace("_before","_after") not in docs for k in docs):
            raise ValueError("a before copy needs its matching after file")
        report = audit(source(args.letter), docs)
        print(json.dumps(report, ensure_ascii=True, indent=2) if args.json else readable(report))
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        print(f"Response audit unavailable: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
