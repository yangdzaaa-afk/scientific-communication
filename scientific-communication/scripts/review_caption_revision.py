#!/usr/bin/env python3
"""Preview one named SVG caption against selected CSV worksheet cells. Never edit either file."""
import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET


SVG = "{http://www.w3.org/2000/svg}"
KEYS = {"worksheet_id", "measurement_id", "figure_id", "panel_id"}
CHOICES = ("accept", "defer", "decline")
SCOPE = ("Direct SVG text content and ID binding; exact selected worksheet cell strings and binding. "
         "Not rendering, scientific validity, author authentication or proof of who edited a file.")
FORMAT = "svg-caption-csv/v1"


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


def selected_names(names):
    require(isinstance(names, list) and names and all(map(string, names))
            and len(set(names)) == len(names) and not KEYS.intersection(names),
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


def worksheet_binding(raw, measurement, fields, figure):
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(rows, [])
    require(len(header) == len(set(header)) and all(map(string, header)) and
            KEYS.union(fields) <= set(header), "Missing, blank or duplicate worksheet header.")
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
    require(string(row["worksheet_id"]) and row["figure_id"] == figure["figure_id"]
            and row["panel_id"] == figure["panel_id"], "Worksheet row does not bind to this figure/panel.")
    require(all(string(row[k]) for k in fields), "Selected worksheet value is blank.")
    return {"worksheet_id": row["worksheet_id"], "measurement_id": measurement,
            "cells": {k: row[k] for k in fields}}


def observe(args, panel, caption, measurement, fields):
    # Digest and parse the same bytes. Absence of byte drift alone never certifies a check.
    fig, sheet = args.figure.read_bytes(), args.worksheet.read_bytes()
    target = figure_binding(fig, panel, caption)
    evidence = worksheet_binding(sheet, measurement, fields, target)
    return {"target": target, "evidence": evidence}, {"figure": digest(fig), "worksheet": digest(sheet)}


def propose(args):
    fields = selected_names(args.field)
    require(all(map(string, (args.panel, args.caption, args.row))), "Need nonblank panel, caption and row IDs.")
    bound, base = observe(args, args.panel, args.caption, args.row, fields)
    require(string(args.replacement) and args.replacement != bound["target"]["caption_text"],
            "Need a nonblank replacement different from the original caption.")
    proposal = {"format": FORMAT, "bound": bound, "base_sha256": base, "replacement": args.replacement}
    return {"proposal_id": fingerprint(proposal), "proposal": proposal}


def read_proposal(path):
    doc = load_record(path)
    p = doc["proposal"]
    require(p["format"] == FORMAT and doc["proposal_id"] == fingerprint(p), "Proposal fingerprint/format mismatch.")
    # Do not let a truncated record turn an unknown dependency into an empty scope.
    target, source = p["bound"]["target"], p["bound"]["evidence"]
    for obj, keys in ((target, ("figure_id", "panel_id", "caption_id", "caption_text")),
                      (source, ("worksheet_id", "measurement_id"))):
        require(all(string(obj[k]) for k in keys), "Incomplete saved binding.")
    selected_names(list(source["cells"]))
    require(isinstance(source["cells"], dict) and all(map(string, source["cells"].values())),
            "Missing saved worksheet values.")
    require(string(p["replacement"]) and p["replacement"] != target["caption_text"], "Invalid replacement.")
    for key in ("figure", "worksheet"):
        val = p["base_sha256"][key]
        require(isinstance(val, str) and len(val) == 64 and all(c in "0123456789abcdef" for c in val),
                "Invalid base artifact revision.")
    return doc["proposal_id"], p


def check(args):
    ident, proposal = read_proposal(args.proposal)
    if args.operation == "decide":
        return {"format": FORMAT, "proposal_id": ident, "disposition": args.disposition}
    decision = load_record(args.decision)
    require(decision["format"] == FORMAT and decision["proposal_id"] == ident
            and decision["disposition"] in CHOICES, "Decision does not match this exact proposal.")
    choice = decision["disposition"]
    expected = proposal["bound"]
    target, evidence = expected["target"], expected["evidence"]
    result = {"proposal_id": ident, "disposition": choice, "operation": args.operation,
              "scope": SCOPE, "base_sha256": proposal["base_sha256"],
              "selection": {"figure_id": target["figure_id"], "panel_id": target["panel_id"],
                            "caption_id": target["caption_id"], "worksheet_id": evidence["worksheet_id"],
                            "measurement_id": evidence["measurement_id"], "fields": sorted(evidence["cells"])}}
    try:
        actual, revision = observe(args, target["panel_id"], target["caption_id"], evidence["measurement_id"],
                                   sorted(evidence["cells"]))
    except (OSError, ValueError, ET.ParseError, csv.Error) as exc:
        return dict(result, status="needs_review", detail=str(exc))
    result["checked_sha256"] = revision
    # Verification of already edited bytes is separate from a preview of an unedited caption.
    verify = args.operation == "verify-text"
    if verify:
        if choice != "accept":
            return dict(result, status="needs_review", detail="No accepted proposal for this text check.")
        target = dict(target, caption_text=proposal["replacement"])
    differences = []
    for section, wanted in (("target", target), ("evidence", evidence)):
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
    return dict(result, status="fresh_preview", preview={"before": target["caption_text"],
                                                         "after": proposal["replacement"]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    new = sub.add_parser("propose", help="Read both files and capture a proposed caption; no disposition.")
    new.add_argument("--panel", required=True, help="Stable group ID, not a visible panel letter.")
    new.add_argument("--caption", required=True, help="Stable ID of a direct plain-text SVG child.")
    new.add_argument("--row", required=True, help="Unique worksheet measurement_id.")
    new.add_argument("--field", required=True, action="append", help="Dependent worksheet column; repeat as needed.")
    new.add_argument("--replacement", required=True, help="Exact proposed text.")
    decide = sub.add_parser("decide", help="Record the author's explicit disposition for one saved proposal.")
    decide.add_argument("disposition", choices=CHOICES)
    preview = sub.add_parser("recheck", help="Reread both current files before showing a scoped preview.")
    verify = sub.add_parser("verify-text", help="After a separate edit, check exact replacement and dependencies.")
    for cmd in (decide, preview, verify):
        cmd.add_argument("proposal", type=Path)
    for cmd in (preview, verify):
        cmd.add_argument("decision", type=Path)
    for cmd in (new, preview, verify):
        cmd.add_argument("--figure", type=Path, required=True)
        cmd.add_argument("--worksheet", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = propose(args) if args.operation == "propose" else check(args)
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError, csv.Error) as exc:
        result = {"status": "invalid_input", "detail": str(exc)}
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 2 if result.get("status") in {"invalid_input", "needs_review"} else 0


if __name__ == "__main__":
    sys.exit(main())
