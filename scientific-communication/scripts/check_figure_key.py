#!/usr/bin/env python3
"""Compare explicit, panel-scoped figure-key definitions in two UTF-8 texts."""
import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

MAX_BYTES = 1_000_000
GLOBAL, UNSCOPED = "all panels", "unscoped"
# These are literal descriptions of marks, not interpretations of their scientific meaning.
COLOR = r"black|white|red|green|blue|gray|grey|orange|purple|yellow|amber|teal|cyan|magenta|brown|pink|violet|navy|gold|maroon|turquoise"
ADJ = rf"open|filled|hollow|solid|dashed|dotted|dash[- ]dotted|dash[- ]dot|double|single|thick|thin|{COLOR}"
NOUN = r"circles?|squares?|triangles?|diamonds?|dots?|stars?|hexagons?|pentagons?|arrows?|lines?|curves?|bars?|box(?:es)?"
# Orientation is a separate literal line attribute; absence is not a wildcard.
AXES = ("horizontal", "vertical")
AXIS = "(?:" + "|".join(AXES) + ")"
DIRECTED_LINE = rf"(?:(?:{ADJ})\s+{AXIS}|{AXIS}(?:\s+(?:{ADJ}))?)\s+lines?"
DIRECTED = re.compile(rf"\b{DIRECTED_LINE}\b", re.I)
EN = rf"(?:{DIRECTED_LINE}|(?:(?:{ADJ})\s+){{1,3}}(?:{NOUN})|asterisks?|daggers?|double daggers?)"
ZH = r"(?:(?:空心|实心|黑色|白色|红色|绿色|蓝色|灰色|橙色|紫色|黄色|琥珀色|青色|棕色|粉色|品红色|粗|细|双|单|虚线|实线|点线){1,3}(?:圆点|圆圈|三角形|方块|菱形|箭头|曲线|线条)|虚线|实线|点线|星号)"
GLYPH = r"[○●△▲□■◇◆*†‡]"
KEY = rf"(?:{EN}|{ZH}|{GLYPH})"
VERB = r"(?:denotes?|indicates?|represents?|marks?|means?|stands? for|表示|代表|指示|[:：=])"
PAIR = re.compile(rf"^(?:(?:the|a|an)\s+)?(?P<key>{KEY})\s*(?P<verb>{VERB})\s*(?P<value>.+?)$", re.I)
# Prefer explicit panel declarations at clause starts. Never infer panel names from sample labels.
SINGLE = re.compile(r"^(?:\(([a-z])\)|（([a-z])）|(?:in\s+)?panel\s+\(?([a-z])\)?\s*[,，:：]|(?:在)?(?:面板|图)\s*\(?([a-z])\)?(?:中)?\s*[,，:：])\s*", re.I)
GLOBAL_START = re.compile(r"^(?:throughout (?:this|the) figure|(?:in|for) all panels|各面板(?:中)?|所有面板(?:中)?)\s*[,，:：]\s*", re.I)
# Match a multiple or range scope before any single panel extraction, including '(a) and (b)'.
MULTI = re.compile(r"^(?:(?:in\s+)?panels\b|(?:面板|图)\s*[a-z]\s*(?:[、和与至到–-])|[（(][a-z][）)]\s*(?:and|or|to|[、和与至到,–—/&-])\s*[（(]?[a-z][）)]?)", re.I)
UNSAFE = re.compile(r"\b(?:not|never|except|unless|may|might|possibly|respectively|whereas|rather than|only in|or vice versa|panel[s]?)\b|并非|不是|不代表|不表示|除外|可能|分别|仅在|仅限|面板", re.I)
# The code does not translate meanings; only these ordinary glyph/cue spellings are equivalent.
CANON = {
    "○":"open circle","●":"filled circle","△":"open triangle","▲":"filled triangle",
    "□":"open square","■":"filled square","◇":"open diamond","◆":"filled diamond",
    "*":"asterisk","†":"dagger","‡":"double dagger",
    "空心圆点":"open circle","空心圆圈":"open circle","实心圆点":"filled circle","实心圆圈":"filled circle",
    "空心方块":"open square","实心方块":"filled square","空心三角形":"open triangle","实心三角形":"filled triangle",
    "虚线":"dashed line","实线":"solid line","点线":"dotted line","实线箭头":"solid arrow","虚线箭头":"dashed arrow","星号":"asterisk",
}

def cue(s):
    s = " ".join(s.lower().split())
    s = re.sub(r"es$", "", s) if s.endswith("boxes") else re.sub(r"s$", "", s)
    parts = s.split()
    if len(parts) >= 3 and parts[-1] == "line" and parts[-2] in AXES:
        s = " ".join([parts[-2], *parts[:-2], "line"])
    return CANON.get(s, s.replace("grey ", "gray "))

def literal(s):
    return unicodedata.normalize("NFC", " ".join(s.split())).strip()

DECL_SIGNAL = re.compile(r"\b(?:denotes?|indicates?|represents?|stands? for|corresponds? to)\b|表示|代表|指示|对应", re.I)


# A numbered figure is a real identifier, not decoration. A compact panel suffix
# on an isolated key heading applies to its following contiguous declaration rows.
FIG_PREFIX = (r"(?:(?:(?:(?P<en_si>supplementary|supplemental|supporting(?:\s+information)?|SI)|(?P<en_main>main(?:[- ](?:text|article|paper|manuscript))?))\s+)?Fig(?:ure)?\.?\s*"
              r"|(?:(?P<zh_si>补充(?:材料)?|附)|(?P<zh_main>主文|正文))?图\s*)")
FIG_ID = r"(?P<id>(?:S[^\S\r\n]*)?\d+)"  # Preserve digits/leading zeros; only the S separator may vary.
FIG_LEAD = re.compile(rf"^\s*{FIG_PREFIX}{FIG_ID}", re.I)
FIG_HEAD = re.compile(rf"^\s*{FIG_PREFIX}{FIG_ID}(?:(?P<p>[a-z])|\s*[（(](?P<q>[a-z])[）)])?"
                      r"\s*(?P<sep>[:：.。—–-]|$)\s*(?P<body>.*)$", re.I)
KEY_HEADING = re.compile(r"(?:(?:author[- ]approved|source|original|written)\s+)?(?:encodings?|(?:marker |figure |symbol )?keys?|legends?|captions?)|(?:作者确认的?)?(?:图例|编码|标记说明)", re.I)

# “Shift vs. the blank” is one literal meaning. A bare comparator, including
# one before the next explicit panel, is not a completed definition.
NEXT_PANEL_PAIR = rf"[（(][a-z][）)]\s*(?:(?:the|a|an)\s+)?{KEY}\s*{VERB}"
CLAUSE_END = re.compile(rf"[;；。!！]|(?<!\bvs)\.(?=\s|$)|\.(?=\s+{NEXT_PANEL_PAIR})|(?<=[?？])", re.I)
DANGLING_COMPARISON = re.compile(r"\b(?:vs\.?|versus)$", re.I)

def figure_headings(text):
    rows=[]
    for i,line in enumerate(text.splitlines(),1):
        m=FIG_LEAD.match(line)  # Identity veto only; not a parsed declaration or evidence of a panel.
        if m:
            ident="".join(m["id"].split()).upper()
            if not ident.startswith("S") and (m["en_si"] or m["zh_si"]): ident="S"+ident
            rows.append({"line":i,"quote":line.strip(),"scope":"figure","key":"figure identity","literal":ident})
    return rows

def cross_layer_identity(source,caption,legend):
    # If the independent source names a figure, the two existing source checks
    # handle identity. An unnumbered key cannot arbitrate between conflicting
    # *written figure headings* in its two deliveries. Never compare their meanings.
    if figure_headings(source): return None
    c,l=figure_headings(caption),figure_headings(legend)
    ci,li=({v["literal"] for v in rows} for rows in (c,l))
    if len(ci)==len(li)==1 and ci!=li:
        return {"code":"scope_unresolved","caption":c[:1],"written_legend":l[:1],
                "detail":"The caption and SVG cite different leading figure identifiers. Check the intended artifact before using the mark matches."}

PAIR_SEP = re.compile(rf"[,，]\s*(?:and\s+|且|并且)?(?=(?:(?:the|a|an)\s+)?{KEY}\s*{VERB})", re.I)


def complete_key_row(chunks):
    """Only compare new directional keys on rows exhausted by explicit assertions.

    Free prose, a leftover figure number, or a parenthetical aside is not an
    independently scoped key. It must not disappear in a green comparison.
    """
    for raw in chunks:
        raw = raw.strip()
        if not raw:
            continue
        prefix = SINGLE.match(raw) or GLOBAL_START.match(raw)
        body = raw[prefix.end():] if prefix else raw
        if MULTI.match(raw) or any(c in body for c in "()（）?？"):
            return False
        if not all(PAIR.fullmatch(s.strip()) for s in PAIR_SEP.split(body)):
            return False
    return True


def unresolved_direction_context(text):
    """A qualified preceding row must not silently turn a direction into a global fact."""
    if not DIRECTED.search(text):
        return None
    for i, original in enumerate(text.splitlines(), 1):
        line = original.strip()
        if not line:
            continue
        if FIG_LEAD.match(line):
            h = FIG_HEAD.match(line)
            if h:
                line = h["body"].strip()
                if not line or KEY_HEADING.fullmatch(line):
                    continue
        if not complete_key_row(CLAUSE_END.split(line)):
            return {"line":i,"scope":"unresolved","quote":original.strip(),
                    "reason":"directional line context is not an independent excerpt of complete key declarations"}
    return None


def declarations(text):
    result, pending = [], []
    direction_context = unresolved_direction_context(text)
    if direction_context:
        pending.append(direction_context)
    section = UNSCOPED
    fresh_heading = False
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            if section is not None and not fresh_heading:
                section = UNSCOPED  # don't leak a completed key list across a paragraph break
            continue
        if section not in (None, UNSCOPED) and not (FIG_LEAD.match(line) or SINGLE.match(line.lstrip()) or
                re.match(rf"^\s*(?:(?:the|a|an)\s+)?{KEY}\s*{VERB}", line, re.I)):
            section = UNSCOPED  # unrelated text breaks the contiguous key list
        scope = section
        fresh_heading = False
        if FIG_LEAD.match(line):
            h = FIG_HEAD.match(line)
            if h and (h["en_main"] or h["zh_main"]) and h["id"].upper().startswith("S"):
                pending.append({"line":i,"scope":"unresolved","quote":line.strip(),"reason":"explicit main figure conflicts with supplementary S label"})
                section = None
                continue
            if not h:
                pending.append({"line":i,"scope":"unresolved","quote":line.strip(),"reason":"unsupported figure/panel heading"})
                section = None
                continue
            panel = (h["p"] or h["q"] or "").lower()
            body = h["body"].strip()
            section = UNSCOPED
            scope = panel or UNSCOPED
            if not body or KEY_HEADING.fullmatch(body):
                section, fresh_heading = scope, True
                continue
            if h["sep"] in ("—","–","-"):
                # Could be e.g. Fig. 1b–d. Don't turn a range into just its first panel.
                pending.append({"line":i,"scope":"unresolved","quote":line.strip(),"reason":"unsupported figure/panel heading"})
                section = None
                continue
            line = body
        inherited = scope
        for raw in CLAUSE_END.split(line):
            raw = raw.strip()
            if not raw:
                continue
            if raw.endswith(("?", "？")):
                if re.search(KEY,raw,re.I) or DECL_SIGNAL.search(raw):
                    pending.append({"line":i,"scope":scope,"quote":raw,"reason":"question, not a definition"})
                continue
            # A range remains unknown for the rest of this paragraph until a new single scope.
            if MULTI.match(raw):
                scope = None
            else:
                g = GLOBAL_START.match(raw)
                m = SINGLE.match(raw)
                if g:
                    scope, raw_clause = GLOBAL, raw[g.end():]
                elif m:
                    scope, raw_clause = next(z.lower() for z in m.groups() if z), raw[m.end():]
                else:
                    raw_clause = raw
                if (g or m) and inherited not in (None, UNSCOPED, scope):
                    pending.append({"line":i,"scope":"unresolved","quote":raw,"reason":"panel declaration conflicts with numbered panel heading"})
                    section = scope = None
                    continue
                if scope is not None:
                    pairs = PAIR_SEP.split(raw_clause)
                    for segment in pairs:
                        segment = segment.strip()
                        if not segment or re.fullmatch(GLYPH, segment):
                            continue  # A plotted standalone mark is not another definition.
                        match = PAIR.fullmatch(segment)
                        if match and direction_context and DIRECTED.fullmatch(match["key"]):
                            continue  # Report once with the complete original context above.
                        if match:
                            value = literal(match["value"])
                            if DANGLING_COMPARISON.search(value):
                                pending.append({"line":i,"scope":scope,"quote":segment,"reason":"comparison reference not stated in this clause"})
                                continue
                            # English finite verb must end before its complement.
                            word_verb = match["verb"].isascii() and match["verb"][-1:].isalpha()
                            bad_boundary = word_verb and (not segment[match.end("verb"):][:1].isspace() or
                                (match["key"][-1:].isascii() and match["key"][-1:].isalpha() and not segment[match.end("key"):match.start("verb")]))
                            if not (bad_boundary or UNSAFE.search(value) or re.search(rf"(?:\band\b|和|及|与)\s*(?:the\s+)?{KEY}\b|{KEY}\s*{VERB}", value, re.I) or re.search(r"[,，].+|^[-–—=]", value)):
                                result.append({"scope":scope, "key":cue(match["key"]), "literal":value, "line":i, "quote":segment})
                                continue
                        if re.search(KEY, segment, re.I) or DECL_SIGNAL.search(segment):
                            pending.append({"line":i,"scope":scope,"quote":segment,"reason":"not a supported unambiguous definition"})
                    continue
            if re.search(KEY, raw, re.I) or DECL_SIGNAL.search(raw):
                pending.append({"line":i,"scope":"unresolved","quote":raw,"reason":"multiple or unresolved panel scope"})
    return result, pending

def compare(source, caption):
    ss, su = declarations(source)
    cs, cu = declarations(caption)
    si, ci = defaultdict(list), defaultdict(list)
    for d in ss:
        si[d["scope"],d["key"]].append(d)
    for d in cs:
        ci[d["scope"],d["key"]].append(d)
    findings = []
    def emit(code, scope, key, expected=(), observed=(), **extra):
        findings.append(dict(code=code,scope=scope,key=key,source=list(expected),caption=list(observed),**extra))

    used = set()
    # An unscoped definition in one document cannot silently stand in for selected panels in the other.
    sh, ch = figure_headings(source), figure_headings(caption)
    ids = sorted({x["literal"] for rows in (sh,ch) for x in rows})
    if len(ids)>1:
        emit("scope_unresolved","figure","figure identity",sh,ch,figure_ids=ids)
        si.clear(); ci.clear()  # single-figure contract: never match panels across figure numbers
    for (scope,key), expected in si.items():
        observed = ci.get((scope,key), [])
        if observed:
            used.add((scope,key))
        if scope not in (UNSCOPED, GLOBAL) and (GLOBAL,key) in ci:
            observed = observed + ci[GLOBAL,key]
            used.add((GLOBAL,key))
        all_source = expected
        if scope not in (UNSCOPED, GLOBAL):
            all_source = all_source + si.get((GLOBAL,key), [])
        sv = {x["literal"] for x in all_source}
        cv = {x["literal"] for x in observed}
        if len(sv) != 1 or len(cv) > 1:
            emit("ambiguous_binding", scope, key, all_source, observed)
        elif not observed:
            maybe = [x for x in cs if x["key"]==key and (x["scope"]==UNSCOPED or scope==UNSCOPED)]
            emit("scope_unresolved" if maybe else "definition_not_found", scope, key, expected, maybe)
        elif sv == cv:
            emit("literal_match",scope,key,expected,observed)
        else:
            others = sorted({k for (s,k),items in si.items() if s in (scope, GLOBAL) and k!=key and cv == {x["literal"] for x in items}})
            emit("assigned_another_key_meaning" if others else "wording_needs_review",scope,key,expected,observed,other_source_keys=others)
    for (scope,key), rows in ci.items():
        if (scope,key) not in used:
            emit("caption_binding_unverified",scope,key,(),rows)
    partial = bool(su or cu or not ss or not cs or any(x["code"]!="literal_match" for x in findings))
    return {"status":"review_required" if partial else "explicit_bindings_match",
            "source_definitions":len(ss),"caption_definitions":len(cs),"findings":findings,
            "unparsed":{"source":su,"caption":cu},"boundary":"Only explicit text bindings were compared. No image, rendering, source truth, reader comprehension or journal policy was verified."}


def written_svg_legend(path):
    """Extract literal SVG text only. No geometric inference, CSS evaluation or rendering."""
    import xml.etree.ElementTree as ET
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES: raise ValueError("SVG exceeds 1 MB")
    # Only UTF-8, no DTD, entities, XML stylesheets or HTML. Never fetch linked content.
    xml = raw.decode("utf-8-sig")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)|<\?xml-stylesheet", xml, re.I):
        raise ValueError("unsupported SVG: DTD, entities or external stylesheet")
    try: root = ET.fromstring(xml)
    except ET.ParseError as exc: raise ValueError("invalid SVG: "+str(exc)) from exc
    ns = "{http://www.w3.org/2000/svg}"
    if root.tag != ns+"svg": raise ValueError("expected a namespace-qualified SVG root")
    # Unknown styling can change what a reader sees. Report this limitation, rather than a visual pass.
    out, loc, limitations = [], [], set()
    hidden = {"defs","desc","title","metadata","clipPath","mask","style","script","symbol","pattern","foreignObject"}
    stack=[(root,0)]
    while stack:
        node, depth = stack.pop()
        if depth>64: raise ValueError("SVG nesting exceeds 64 levels")
        tag=node.tag
        if not isinstance(tag,str) or not tag.startswith(ns): continue
        tag=tag[len(ns):]
        if tag in {"style","use","switch"}: limitations.add("CSS, conditional or reused content was not evaluated")
        if tag in hidden or tag in {"use","switch"}: continue
        style=dict(item.split(":",1) for item in (z.strip() for z in node.get("style","").split(";")) if ":" in item)
        attrs={k:v.strip().lower() for k,v in {**node.attrib,**{k.strip():v for k,v in style.items()}}.items()}
        if attrs.get("display")=="none" or attrs.get("visibility") in {"hidden","collapse"} or attrs.get("opacity") in {"0","0.0","0%"}: continue
        if tag=="text":
            # For mixed formatting, CSS can omit or rearrange individual spans; do not concatenate them blindly.
            if len(node):
                limitations.add("text with nested spans was not interpreted")
                continue
            val=literal(node.text or "")
            if val:
                out.append(val)
                loc.append({"line":len(out),"svg_text_id":node.get("id"),"text":val})
            continue
        stack.extend((child,depth+1) for child in reversed(list(node)))
    return "\n".join(out),loc,sorted(limitations)

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True, help="authoritative source excerpt for ONE figure")
    p.add_argument("--caption", type=Path, required=True, help="delivered caption/legend excerpt for that figure")
    p.add_argument("--legend-svg", type=Path, help="optional actual SVG containing explicitly written legend definitions")
    args = p.parse_args(argv)
    def read(path):
        with path.open("rb") as f: raw = f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES: raise ValueError("input exceeds 1 MB")
        return raw.decode("utf-8-sig")
    try:
        source = read(args.source)
        caption = read(args.caption)
        result = compare(source, caption)
        if args.legend_svg:
            legend, locations, limitations = written_svg_legend(args.legend_svg)
            visual = compare(source,legend)
            if not visual["caption_definitions"] and not visual["unparsed"]["caption"]:
                # Text labels beside geometry are not written symbol-to-meaning declarations.
                # A single coverage limit, not one apparent author defect per missing key.
                limitations.append("no explicit written key in extracted SVG text; no geometry-to-label binding inferred")
                visual["findings"] = []
            visual["extraction"] = {"kind":"simple SVG text layer, not a rendered observation","locations":locations,"limitations":limitations}
            result["written_legend"] = visual
            mismatch = cross_layer_identity(source,caption,legend)
            if mismatch:
                result["figure_identity_conflict"] = mismatch
                result["status"] = "review_required"
            if limitations or visual["status"]!="explicit_bindings_match": result["status"]="review_required"
    except (OSError, UnicodeError, ValueError) as e:
        print(str(e), file=sys.stderr); return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"]=="explicit_bindings_match" else 1

if __name__ == "__main__":
    raise SystemExit(main())
