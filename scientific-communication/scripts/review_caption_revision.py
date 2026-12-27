#!/usr/bin/env python3
"""Recheck one named SVG caption or bookmarked DOCX paragraph on current artifacts. Never edit inputs."""
import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from zipfile import BadZipFile
from xml.etree import ElementTree as ET


SVG = "{http://www.w3.org/2000/svg}"

CHOICES = ("accept", "defer", "decline")
SCOPE = ("Direct SVG text content and ID binding; exact selected worksheet cell strings and binding. "
         "Not rendering, scientific validity, author authentication or proof of who edited a file.")
FORMAT = "svg-caption-csv/v1"
WORD = "word-bookmark/v1"
WORD_SCOPE = ("Named main-body Word bookmark, persistent paragraph identity and literal native plain text; "
              "no field update, Word render, other paragraphs, author authentication or scientific validation.")
READ_ERRORS = (OSError, ValueError, ET.ParseError, csv.Error, BadZipFile, RuntimeError)
# The existing SVG v1 wire format and saved decisions remain valid.
SPECS = {
    FORMAT: ("figure", "caption_text", ("figure_id", "panel_id", "caption_id"), ("figure_id", "panel_id")),
    WORD: ("manuscript", "paragraph_text", ("document_id", "bookmark", "paragraph_id"), ("document_id", "bookmark")),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def string(value):
    return isinstance(value, str) and bool(value.strip())


def load_record(path):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "Duplicate JSON key in saved record.")
        return result
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def selected_names(names, links):
    require(isinstance(names, list) and names and all(map(string, names))
            and len(set(names)) == len(names) and not {"worksheet_id", "measurement_id", *links}.intersection(names),
            "Name one or more distinct non-key worksheet fields.")
    return sorted(names)


def figure_binding(raw, panel_id, caption_id):
    xml = raw.decode("utf-8-sig")
    require("<!DOCTYPE" not in xml, "SVG document types are unsupported.")
    root = ET.fromstring(xml)
    require(root.tag == SVG + "svg" and string(root.get("id")), "Need a named root SVG.")

    def element(ident):
        matches = [e for e in root.iter() if e.get("id") == ident]
        require(len(matches) == 1, f"SVG ID {ident!r}: expected one element, found {len(matches)}.")
        return matches[0]

    element(root.get("id"))
    panel, caption = element(panel_id), element(caption_id)
    require(panel.tag == SVG + "g" and caption.tag == SVG + "text" and caption in list(panel),
            "Named caption must be a direct SVG text child of the named panel group.")
    require(not len(caption) and string(caption.text), "Need a nonblank, plain SVG text node (no child markup).")
    return {"figure_id": root.get("id"), "panel_id": panel_id, "caption_id": caption_id,
            "caption_text": caption.text}


def worksheet_binding(raw, measurement, fields, target, links):
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(rows, [])
    require(len(header) == len(set(header)) and all(map(string, header)) and
            {"worksheet_id", "measurement_id", *links, *fields} <= set(header), "Missing, blank or duplicate worksheet header.")
    matches = []
    for values in rows:
        if not values:
            continue
        require(len(values) == len(header), f"Malformed worksheet row ending on line {rows.line_num}.")
        row = dict(zip(header, values))
        if row["measurement_id"] == measurement:
            matches.append(row)
    require(len(matches) == 1, f"Worksheet row {measurement!r}: expected one binding, found {len(matches)}.")
    row = matches[0]
    require(string(row["worksheet_id"]) and all(row[k] == target[k] for k in links),
            "Worksheet row does not bind to the selected object.")
    require(all(string(row[k]) for k in fields), "Selected worksheet value is blank.")
    return {"worksheet_id": row["worksheet_id"], "measurement_id": measurement,
            "cells": {k: row[k] for k in fields}}


def observe(args, fmt, selectors, measurement, fields):
    # Digest the same bytes that are parsed, not another read of the path.
    role, _, _, links = SPECS[fmt]
    path = getattr(args, role)
    require(path is not None, f"Proposal requires --{role}.")
    if fmt == WORD:
        from word_bookmark import LIMIT, word_binding
        require(path.is_file() and path.stat().st_size <= LIMIT, "Need a regular DOCX <=16 MiB.")
        raw = path.read_bytes()
        target = word_binding(raw, selectors["bookmark"])
    else:
        raw = path.read_bytes()
        target = figure_binding(raw, selectors["panel_id"], selectors["caption_id"])
    revision = {role: digest(raw)}
    bound = {"target": target}
    require((args.worksheet is not None) == (measurement is not None),
            "Supply exactly the worksheet dependency named by this proposal.")
    if measurement is not None:
        sheet = args.worksheet.read_bytes()
        bound["evidence"] = worksheet_binding(sheet, measurement, fields, target, links)
        revision["worksheet"] = digest(sheet)
    return bound, revision


def propose(args):
    fmt = WORD if args.manuscript is not None else FORMAT
    _, text_key, _, links = SPECS[fmt]
    if fmt == WORD:
        require(string(args.bookmark) and args.panel is None and args.caption is None,
                "Use --bookmark (not SVG IDs) for a manuscript.")
        selectors = {"bookmark": args.bookmark}
    else:
        require(all(map(string, (args.panel, args.caption))) and args.bookmark is None,
                "Use --panel and --caption (not --bookmark) for SVG.")
        selectors = {"panel_id": args.panel, "caption_id": args.caption}
    if fmt == FORMAT or args.worksheet is not None or args.row is not None or args.field is not None:
        require(args.worksheet is not None and string(args.row), "Need --worksheet, --row and --field together.")
        fields = selected_names(args.field, links)
    else:
        fields = []
    bound, base = observe(args, fmt, selectors, args.row, fields)
    require(string(args.replacement) and args.replacement != bound["target"][text_key],
            "Need a nonblank replacement different from the original text.")
    if fmt == WORD:
        require(not any(c in args.replacement for c in "\r\n\t"), "One plain paragraph only.")
    proposal = {"format": fmt, "bound": bound, "base_sha256": base, "replacement": args.replacement}
    return {"proposal_id": fingerprint(proposal), "proposal": proposal}


def read_proposal(path):
    doc = load_record(path)
    p = doc["proposal"]
    fmt = p["format"]
    require(fmt in SPECS and doc["proposal_id"] == fingerprint(p), "Proposal fingerprint/format mismatch.")
    role, text_key, id_keys, links = SPECS[fmt]
    target = p["bound"]["target"]
    require(all(string(target[k]) for k in (*id_keys, text_key)), "Incomplete target binding.")
    if fmt == WORD:
        require(isinstance(target["paragraph_style"], str), "Missing Word style binding.")
    roles = {role}
    if fmt == FORMAT or "evidence" in p["bound"]:
        source = p["bound"]["evidence"]
        roles.add("worksheet")
        require(all(string(source[k]) for k in ("worksheet_id", "measurement_id")), "Incomplete worksheet binding.")
        require(isinstance(source["cells"], dict) and all(map(string, source["cells"].values())),
                "Missing saved worksheet values.")
        selected_names(list(source["cells"]), links)
    require(string(p["replacement"]) and p["replacement"] != target[text_key], "Invalid replacement.")
    require(roles == set(p["base_sha256"]), "Artifact roles differ from the saved bindings.")
    for val in p["base_sha256"].values():
        require(isinstance(val, str) and len(val) == 64 and all(c in "0123456789abcdef" for c in val),
                "Invalid base artifact revision.")
    return doc["proposal_id"], p


def check(args):
    ident, proposal = read_proposal(args.proposal)
    fmt = proposal["format"]
    _, text_key, id_keys, _ = SPECS[fmt]
    if args.operation == "decide":
        return {"format": fmt, "proposal_id": ident, "disposition": args.disposition}
    decision = load_record(args.decision)
    require(decision["format"] == fmt and decision["proposal_id"] == ident
            and decision["disposition"] in CHOICES, "Decision does not match this exact proposal.")
    choice = decision["disposition"]
    expected = proposal["bound"]
    target, evidence = expected["target"], expected.get("evidence")
    selection = {k: target[k] for k in id_keys}
    if evidence:
        selection.update(worksheet_id=evidence["worksheet_id"], measurement_id=evidence["measurement_id"],
                         fields=sorted(evidence["cells"]))
    scope = SCOPE if fmt == FORMAT else WORD_SCOPE + (" Dependency scope: the named CSV row and selected cells." if evidence else
                                                     " Text-only proposal; no worksheet or evidence checked.")
    result = {"proposal_id": ident, "disposition": choice, "operation": args.operation,
              "scope": scope, "base_sha256": proposal["base_sha256"], "selection": selection}
    try:
        actual, revision = observe(args, fmt, target, evidence["measurement_id"] if evidence else None,
                                   sorted(evidence["cells"]) if evidence else [])
    except READ_ERRORS as exc:
        return dict(result, status="needs_review", detail=str(exc))
    result["checked_sha256"] = revision
    # Verification of already edited bytes is separate from previewing an unedited target.
    verify = args.operation == "verify-text"
    if verify:
        if choice != "accept":
            return dict(result, status="needs_review", detail="No accepted proposal for this text check.")
        target = dict(target, **{text_key: proposal["replacement"]})
    differences = []
    for section, wanted in (("target", target), ("evidence", evidence)):
        if wanted is None:
            continue
        for key, old in wanted.items():
            new = actual[section][key]
            if old != new:
                differences.append({"binding": section, "field": key, "expected": old, "found": new})
    if differences:
        return dict(result, status="needs_review", differences=differences)
    if verify:
        return dict(result, status="replacement_text_matches_selected_scope", readback=actual)
    if choice != "accept":
        return dict(result, status={"defer": "quiet_deferred", "decline": "quiet_declined"}[choice])
    return dict(result, status="fresh_preview", preview={"before": target[text_key],
                                                         "after": proposal["replacement"]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    new = sub.add_parser("propose", help="Read the selected artifact(s) and capture proposed text; no disposition.")
    new.add_argument("--bookmark", help="Stable whole-paragraph Word bookmark.")
    new.add_argument("--panel", help="Stable group ID, not a visible panel letter.")
    new.add_argument("--caption", help="Stable ID of a direct plain-text SVG child.")
    new.add_argument("--row", help="Unique worksheet measurement_id.")
    new.add_argument("--field", action="append", help="Dependent worksheet column; repeat as needed.")
    new.add_argument("--replacement", required=True, help="Exact proposed text.")
    decide = sub.add_parser("decide", help="Record the author's explicit disposition for one saved proposal.")
    decide.add_argument("disposition", choices=CHOICES)
    preview = sub.add_parser("recheck", help="Reread all selected current artifacts before showing a scoped preview.")
    verify = sub.add_parser("verify-text", help="After a separate edit, check exact replacement and dependencies.")
    for cmd in (decide, preview, verify):
        cmd.add_argument("proposal", type=Path)
    for cmd in (preview, verify):
        cmd.add_argument("decision", type=Path)
    for cmd in (new, preview, verify):
        kind = cmd.add_mutually_exclusive_group(required=True)
        kind.add_argument("--figure", type=Path, help="SVG figure.")
        kind.add_argument("--manuscript", type=Path, help="DOCX with a stable whole-paragraph bookmark.")
        cmd.add_argument("--worksheet", type=Path, help="Bound CSV (required for SVG, optional for DOCX).")
    args = parser.parse_args()
    try:
        result = propose(args) if args.operation == "propose" else check(args)
    except READ_ERRORS + (TypeError, KeyError) as exc:
        result = {"status": "invalid_input", "detail": str(exc)}
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 2 if result.get("status") in {"invalid_input", "needs_review"} else 0


if __name__ == "__main__":
    sys.exit(main())
