"""Read two independent, explicit panel records. No image inference or rewriting."""
import hashlib
import json
import re

from check_figure_key import FIG_PREFIX, FIG_ID, figure_headings

# An inline reference can change the scope even without a line break.
FIGURE = re.compile(FIG_PREFIX + FIG_ID, re.I)
NAMED = r"(?:Panel\s+|面板\s*)[\w-]{1,80}\s*[:：]"
NEXT = re.compile(rf"(?<=[.;。；])\s*(?=[(（][\w-]{{1,80}}[)）]|{NAMED})", re.I)
CROSS = re.compile(r"[(（][a-zA-Z0-9][)）]|\bpanels?\s+[\w-]+|面板\s*[\w-]+|all panels|both panels|所有面板|各面板|全部面板|各图|均为上述", re.I)
MARK = re.compile(r"^\s*(?:[(（](?P<bracket>[\w-]+)[)）]|(?:Panel\s+|面板\s*)(?P<name>[\w-]+)\s*[:：])", re.I)
LABEL = re.compile(r"(sample|样品|unit|单位|n|version|版本|error[_ ]type|误差类型|error[_ ]source|误差来源)\s*[:：=]\s*(.+)", re.I)
KEYS = {"sample":"sample","样品":"sample","unit":"unit","单位":"unit","n":"n",
        "version":"version","版本":"version","error_type":"error_type","误差类型":"error_type",
        "error_source":"error_source","误差来源":"error_source"}
ERROR = re.compile(r"((?:mean|均值)\s*(?:±|\+/-)|error bars?\s+(?:show|represent|indicate)|误差(?:棒|线)\s*(?:表示|为))?\s*(SEM|SD|SE|CI|ERR|standard deviation|standard error of the mean|标准差|标准误差|均值标准误|标准误)", re.I)
ALIASES = {"standard deviation":"SD","标准差":"SD","standard error of the mean":"SEM",
           "均值标准误":"SEM","标准误差":"SE","标准误":"SE"}


def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate key in panel facts")
    return data


def read(path):
    with path.open("rb") as stream:
        data = stream.read(1_000_001)
    if len(data) > 1_000_000:
        raise ValueError("panel evidence exceeds 1 MB")
    return data.decode("utf-8-sig")


def source_figure(data):
    # A presentation page is not a manuscript figure number.
    ids = set()
    for record in [data, *data["panels"]]:
        for name in ("figure", "figure_id", "figure_number"):
            value = record.get(name)
            if value is None:
                continue
            label = str(value).strip()
            if re.fullmatch(r"S?\s*\d+", label, re.I):
                label = "Figure " + label
            if not FIGURE.fullmatch(label):
                raise ValueError("unrecognized figure identifier in panel facts")
            ids.add(figure_headings(label)[0]["literal"])
    if len(ids) > 1:
        raise ValueError("panel facts refer to multiple figures")
    return next(iter(ids), None)


def excerpt(text, expected):
    heads = [(n, m) for n, line in enumerate(text)
             for m in FIGURE.finditer(line)]
    if not heads:
        return "unverified"
    n, match = heads[0]
    if len(heads) != 1 or any(line.strip() for line in text[:n]) or text[n][:match.start()].strip():
        return "ambiguous"
    found = figure_headings(match[0])[0]["literal"]
    if expected and found != expected:
        return "mismatch"
    tail = text[n][match.end():]
    # Figure 3b: ... identifies b alone; don't discard that suffix.
    compact = re.fullmatch(r"([a-zA-Z])\s*[.。:：]\s*(.+)", tail)
    if compact:
        text[n] = f"({compact[1]}) {compact[2]}"
    elif re.match(r"[a-zA-Z]", tail):
        return "ambiguous"
    else:
        text[n] = re.sub(r"^\s*[.。:：]?\s*", "", tail)
    return "matched" if expected else "unverified"


def panels(path):
    data = json.loads(read(path), object_pairs_hook=unique)
    if (not isinstance(data, dict) or data.get("schema") != "panel-facts/1"
            or not isinstance(data.get("panels"), list) or not data["panels"]):
        raise ValueError("need a nonempty panel-facts/1 record")
    rows = {}
    for i, row in enumerate(data["panels"]):
        key = row.get("id") if isinstance(row, dict) else None
        if not isinstance(key, str) or not re.fullmatch(r"[\w-]{1,80}", key) or key in rows:
            raise ValueError("invalid or duplicate panel ID")
        for field in set(KEYS.values()):
            value = row.get(field)
            if value is None:
                continue
            valid = (type(value) is int and value > 0 if field == "n" else
                     isinstance(value, str) and 0 < len(value) <= 80 and value.isprintable())
            if not valid or (field == "error_type" and value not in ("SD","SE","SEM","CI","ERR")):
                raise ValueError(f"{key}: invalid panel fact {field}")
        rows[key] = (i, row)
    expected = source_figure(data)
    # A declaration on one panel does not establish the others' provenance.
    complete = expected and (any(data.get(k) is not None for k in ("figure", "figure_id", "figure_number"))
                             or all(any(row.get(k) is not None for k in ("figure", "figure_id", "figure_number"))
                                    for row in data["panels"]))
    return rows, expected, complete, data.get("deck_sha256")


def deck_identity(deck, expected):
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
        return "missing_digest"
    if deck.suffix.lower() != ".pptx" or not deck.is_file():
        raise ValueError("provide a regular .pptx file for --panel-deck")
    # Only the byte identity is needed, never unzip or run a presentation.
    digest = hashlib.sha256()
    with deck.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return "matched" if digest.hexdigest() == expected.lower() else "mismatch"


def claims(body):
    values = {}
    skipped = False
    body = re.sub(r"[(（]\s*(n\s*=\s*[0-9]+)\s*[)）](?=\s*(?:[.。;；,，]|$))", r";\1", body)
    for part in re.split(r"[;；,，。]|\.\s+", body):
        part = part.strip().removesuffix(".")
        if not part:
            continue
        label = LABEL.fullmatch(part)
        if label:
            field = KEYS[label[1].lower().replace(" ", "_")]
            value = label[2].strip()
        else:
            field, value = "error_type", part
        if field == "error_type":
            error = ERROR.fullmatch(value)
            if not error or not (label or error[1]):
                skipped = True
                continue
            value = ALIASES.get(error[2].lower(), error[2].upper())
        if field == "n" and (label[1] != "n" or not re.fullmatch(r"[1-9][0-9]*", value)):
            skipped = True
            continue
        values.setdefault(field, []).append(value)
    return values, skipped


def compare(facts, caption, coverage, add, ref, deck=None):
    rows, expected_figure, complete, expected_digest = panels(facts)
    coverage.update(panels=len(rows), compared=0,
                    deck_identity="not_requested" if deck is None else "not_checked")
    coverage["limits"].append("Explicit claims only. No rendered panel or original data verified.")
    lines = {}
    text = read(caption).splitlines()
    identity = excerpt(text, expected_figure)
    if identity == "matched" and not complete:
        identity = "unverified"
    coverage["figure_identity"] = identity
    if identity in ("ambiguous", "mismatch"):
        coverage["state"] = "partial"
        add("coverage", "figure_scope", "Need one unambiguous caption for the same figure; no panel comparison.",
            [ref(facts, "figure identity", expected_figure), ref(caption, "figure identity", next((line for line in text if line.strip()), ""))])
        return
    if identity == "unverified":
        coverage["limits"].append("Local fields only: manuscript figure identity not verified on both sides.")
    if deck is not None:
        coverage["files_supplied"].append(str(deck))
        status = coverage["deck_identity"] = deck_identity(deck, expected_digest)
        if status != "matched":
            coverage["state"] = "partial"
            add("coverage", "deck_"+status, "Missing or different deck SHA-256; no panel comparison.",
                [ref(facts, "deck_sha256"), ref(deck)])
            return
    # A closing, detached statistical sentence may refer to the entire figure.
    segments = [(n, chunk) for n, line in enumerate(text, 1) if line.strip()
                for chunk in NEXT.split(line)]
    for i, (number, line) in enumerate(segments):
        marker = MARK.match(line)
        key = (marker["bracket"] or marker["name"]) if marker else None
        body = line[marker.end():] if marker else line
        if key not in rows or CROSS.search(body):
            coverage["state"] = "partial"
            add("coverage", "unbound_panel", "No unique panel binding; inspect this line.",
                [ref(caption, f"line {number}", line)])
            continue
        if i and i == len(segments)-1:
            first, *tail = re.split(r"。|\.\s+", body, maxsplit=1)
            if tail and tail[0].strip():
                coverage["state"] = "partial"
                add("coverage", "possible_global_note", "Closing sentence may apply to several panels.",
                    [ref(caption, f"line {number}", tail[0])])
                body = first
        lines.setdefault(key, []).append((number, body))
    for key, (i, row) in rows.items():
        loc = f"panels[{i}] ({key})"
        hits = lines.get(key, [])
        if len(hits) != 1:
            coverage["state"] = "partial"
            add("coverage", "panel_scope", f"({key}): expected one caption line, found {len(hits)}.",
                [ref(facts, loc)] + [ref(caption, f"line {n}") for n, _ in hits])
            continue
        number, body = hits[0]
        claims_here, skipped = claims(body)
        where = f"line {number} ({key})"
        if skipped or not claims_here:
            coverage["state"] = "partial"
            add("coverage", "unparsed_panel_text", f"({key}): text outside supported labels; inspect manually.",
                [ref(facts, loc), ref(caption, where, body)])
        for field, values in claims_here.items():
            expected = row.get(field)
            evidence = [ref(facts, loc+"."+field, expected if expected is not None else "not supplied"),
                        ref(caption, where, "; ".join(values))]
            if len(values) != 1 or expected is None or (field == "error_type" and "ERR" in (expected, values[0])):
                coverage["state"] = "partial"
                add("inspect", "panel_fact_unresolved", f"({key}) {field}: ambiguous or missing evidence; do not infer.", evidence)
            else:
                coverage["compared"] += 1
                if str(expected) != values[0]:
                    add("check_first", "panel_"+field+"_difference",
                        f"({key}) {field}: figure record {expected} vs caption {values[0]}; check scope.", evidence)
