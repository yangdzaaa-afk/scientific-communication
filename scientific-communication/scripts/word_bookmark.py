"""Read one persistent, whole-paragraph bookmark in a conventional transitional DOCX."""
import io
import re
from zipfile import ZipFile

from word_parts import LIMIT, W, word_body, xml_part


W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
RANGES = ("bookmark", "commentRange", "perm", "moveFromRange", "moveToRange",
          "customXmlInsRange", "customXmlDelRange", "customXmlMoveFromRange", "customXmlMoveToRange")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def relationship(rels, kind, target, optional=False):
    links = [r for r in rels.findall(REL + "Relationship") if r.get("Type") == kind]
    if optional and not links:
        return False
    require(rels.tag == REL + "Relationships" and len(links) == 1 and
            links[0].get("TargetMode", "Internal") == "Internal" and links[0].get("Target") == target,
            f"Expected one conventional internal relationship to {target}.")
    return True


def number_id(node):
    raw = node.get(W + "id", "")
    return int(raw) if re.fullmatch(r"[0-9]{1,10}", raw) else None


def preceding_ranges(body, target):
    # A direct paragraph can still be a cached result of a field opened earlier.
    fields, open_ranges = 0, set()
    for e in body.iter():
        if e is target:
            break
        if e.tag.endswith("}AlternateContent") and any(
                n.tag == W + "fldChar" or (n.tag.startswith(W) and n.tag.endswith(("Start", "End")))
                for n in e.iter()):
            raise ValueError("Conditional field or range preceding the bookmarked paragraph.")
        if e.tag == W + "fldChar":
            token = e.get(W + "fldCharType")
            require(token in {"begin", "separate", "end"}, "Unknown preceding field boundary.")
            if token != "begin":
                require(fields > 0, "Unpaired preceding field.")
            fields += int(token == "begin") - int(token == "end")
        elif e.tag.startswith(W) and e.tag.endswith(("Start", "End")):
            tag = e.tag[len(W):]
            stem = tag.removesuffix("Start") if tag.endswith("Start") else tag.removesuffix("End")
            if stem in RANGES:
                key = (stem, number_id(e))
                require(key[1] is not None, "Unresolved preceding range ID.")
                if tag.endswith("Start"):
                    require(key not in open_ranges, "Ambiguous preceding range.")
                    open_ranges.add(key)
                else:
                    require(key in open_ranges, "Unpaired preceding range.")
                    open_ranges.remove(key)
    require(not fields and not open_ranges, "Selected paragraph lies inside a field or another marked range.")


def style_numbering(styles, numbering, style_id):
    # Inspect the selected paragraph style and its ancestors, not unrelated style changes.
    used = set()
    if styles is not None:
        require(styles.tag == W + "styles", "Unrecognized Word styles.")
        defaults = styles.find(W + "docDefaults")
        forbidden = {W + key for key in ("numPr", "pPrChange", "rPrChange", "vanish", "webHidden")}
        def plain(style):
            require(not any(e.tag in forbidden or e.tag.endswith("}AlternateContent") for e in style.iter()),
                    "Numbered, hidden, revision-marked or alternate style is not plain text.")
        if defaults is not None:
            plain(defaults)
        choices = [e for e in styles.findall(W + "style") if e.get(W + "type") == "paragraph"]
        if not style_id:
            default = [e for e in choices if e.get(W + "default") in {"true", "on", "1"}]
            require(len(default) <= 1, "Ambiguous default paragraph style.")
            style_id = default[0].get(W + "styleId") if default else None
        while style_id:
            match = [s for s in choices if s.get(W + "styleId") == style_id]
            require(len(match) == 1 and style_id not in used, "Missing, cyclic or ambiguous paragraph style.")
            used.add(style_id)
            plain(match[0])
            parents = match[0].findall(W + "basedOn")
            require(len(parents) <= 1, "Ambiguous style ancestry.")
            style_id = parents[0].get(W + "val") if parents else None
    else:
        require(not style_id, "Unresolved paragraph style binding.")
    if numbering is not None:
        require(numbering.tag == W + "numbering" and not any(
            n.get(W + "val") in used for n in numbering.iter(W + "pStyle")),
            "The selected paragraph style is bound to automatic numbering.")


def native_target(doc, body, bookmark):
    require(0 < len(bookmark) <= 40 and bookmark[0].isalpha()
            and all(c.isalnum() or c == "_" for c in bookmark), "Need an explicit user bookmark name.")
    starts = list(doc.iter(W + "bookmarkStart"))
    selected = [n for n in starts if n.get(W + "name", "").casefold() == bookmark.casefold()]
    require(len(selected) == 1 and selected[0].get(W + "name") == bookmark,
            "Bookmark absent, renamed or ambiguous in main document.")
    start = selected[0]
    ident = number_id(start)
    ends = [n for n in doc.iter(W + "bookmarkEnd") if number_id(n) == ident]
    require(ident is not None and sum(number_id(n) == ident for n in starts) == 1 and len(ends) == 1,
            "Bookmark ID pairing is missing or ambiguous.")
    paras = [p for p in body.findall(W + "p") if start in list(p)]
    require(len(paras) == 1, "Bookmark must be in a direct main-body paragraph.")
    p = paras[0]
    pid = p.get(W14 + "paraId", "").upper()
    require(re.fullmatch(r"[0-9A-F]{8}", pid) and 0 < int(pid, 16) < 0x80000000 and
            sum(e.get(W14 + "paraId", "").upper() == pid for e in doc.iter()) == 1,
            "Need one persistent, unambiguous Word paragraph ID.")
    preceding_ranges(body, p)
    blocks = list(body)
    i = blocks.index(p)
    if i:
        mark = blocks[i - 1].find("./" + W + "pPr/" + W + "rPr")
        require(mark is None or not any(e.tag in {W + k for k in ("del", "ins", "moveFrom", "moveTo")}
                                        for e in mark), "Adjacent tracked paragraph boundary.")
    nodes = list(p)
    style_id = ""
    if nodes and nodes[0].tag == W + "pPr":
        props = list(nodes.pop(0))
        require(not props or (len(props) == 1 and props[0].tag == W + "pStyle" and
                              props[0].get(W + "val") and not len(props[0])),
                "Only a plain paragraph with an optional paragraph style is supported.")
        style_id = props[0].get(W + "val") if props else ""
    require(len(nodes) >= 3 and nodes[0] is start and nodes[-1] is ends[0],
            "Bookmark must surround the entire paragraph text, without other markers.")
    words = []
    proofing = set()
    for run in nodes[1:-1]:
        # Word may split an ordinary technical name into runs around spelling
        # or grammar annotations. These four empty markers do not supply text.
        if run.tag == W + "proofErr":
            kind = run.get(W + "type")
            require(set(run.attrib) == {W + "type"} and not len(run) and not (run.text or "").strip()
                    and kind in {"spellStart", "spellEnd", "gramStart", "gramEnd"},
                    "Unsupported Word proofing marker inside bookmark.")
            stem = kind.removesuffix("Start").removesuffix("End")
            if kind.endswith("Start"):
                require(stem not in proofing, "Ambiguous Word proofing range inside bookmark.")
                proofing.add(stem)
            else:
                require(stem in proofing, "Unpaired Word proofing marker inside bookmark.")
                proofing.remove(stem)
            continue
        require(run.tag == W + "r" and len(run) and all(t.tag == W + "t" and not len(t) for t in run),
                "Field, rich run, tracked change, break or other non-plain content inside bookmark.")
        for t in run:
            value = t.text or ""
            require(not any(c in value for c in "\r\n\t"), "Embedded control in Word text.")
            require(value == value.strip() or t.get("{http://www.w3.org/XML/1998/namespace}space") == "preserve",
                    "Unpreserved edge whitespace in Word text.")
            words.append(value)
    require(not proofing, "Unclosed Word proofing range inside bookmark.")
    text = "".join(words)
    require(text.strip(), "Blank bookmarked text.")
    return {"bookmark": bookmark, "paragraph_id": pid, "paragraph_style": style_id, "paragraph_text": text}


def word_reader(raw):
    """Parse one immutable package snapshot; recheck each individual binding on it."""
    require(len(raw) <= LIMIT, "DOCX exceeds the 16 MiB package limit.")
    with ZipFile(io.BytesIO(raw)) as z:
        rels = xml_part(z, "_rels/.rels")
        relationship(rels, OFFICE + "officeDocument", "word/document.xml")
        types = xml_part(z, "[Content_Types].xml")
        main = [n.get("ContentType") for n in types.findall(CT + "Override")
                if n.get("PartName") == "/word/document.xml"]
        require(types.tag == CT + "Types" and
                main == ["application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"],
                "Expected a non-macro Word manuscript main part.")
        rels = xml_part(z, "word/_rels/document.xml.rels")
        relationship(rels, OFFICE + "settings", "settings.xml")
        settings = xml_part(z, "word/settings.xml")
        ids = settings.findall(W14 + "docId")
        docid = ids[0].get(W14 + "val", "").upper() if len(ids) == 1 else ""
        require(settings.tag == W + "settings" and re.fullmatch(r"[0-9A-F]{8}", docid)
                and 0 < int(docid, 16) < 0x80000000, "Need a unique valid native w14:docId in settings.")
        doc, body = word_body(xml_part(z, "word/document.xml"))
        has_styles = relationship(rels, OFFICE + "styles", "styles.xml", optional=True)
        require(has_styles or "word/styles.xml" not in z.namelist(), "Unresolved paragraph style binding.")
        styles = xml_part(z, "word/styles.xml") if has_styles else None
        numbering = (xml_part(z, "word/numbering.xml") if
                     relationship(rels, OFFICE + "numbering", "numbering.xml", optional=True) else None)

    def bind(bookmark):
        target = native_target(doc, body, bookmark)
        style_numbering(styles, numbering, target["paragraph_style"])
        return {"document_id": docid, **target}
    return bind
