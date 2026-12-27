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


def worksheet_reader(raw, only=None):
    """Index the snapshot once; single-item checks retain only their requested row."""
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(rows, [])
    require(len(header) == len(set(header)) and all(map(string, header)) and
            {"worksheet_id", "measurement_id"} <= set(header), "Missing, blank or duplicate worksheet header.")
    index = {}
    key = header.index("measurement_id")
    for values in rows:
        if not values:
            continue
        require(len(values) == len(header), f"Malformed worksheet row ending on line {rows.line_num}.")
        ident = values[key]
        if only is None or only == ident:
            index[ident] = None if ident in index else values  # duplicates never become a binding

    def bind(measurement, fields, target, links):
        require(set(links).union(fields) <= set(header), "Missing worksheet binding or selected field.")
        require(index.get(measurement) is not None, f"Missing or ambiguous worksheet row {measurement!r}.")
        row = dict(zip(header, index[measurement]))
        require(string(row["worksheet_id"]) and all(row[k] == target[k] for k in links),
                "Worksheet row does not bind to the selected object.")
        require(all(string(row[k]) for k in fields), "Selected worksheet value is blank.")
        return {"worksheet_id": row["worksheet_id"], "measurement_id": measurement,
                "cells": {k: row[k] for k in fields}}
    return bind


def read_artifact(role, path, only=None, limit=None):
    # Hash and parse the exact bytes of the same read.
    if role == "manuscript":
        from word_bookmark import LIMIT, word_reader
        limit = LIMIT
    if limit is None:
        raw = path.read_bytes()
    else:
        require(path.is_file() and path.stat().st_size <= limit, f"Need a regular {role} <=16 MiB.")
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        require(len(raw) <= limit, f"{role} exceeds the 16 MiB limit.")
    if role == "manuscript":
        reader = word_reader(raw)
    elif role == "worksheet":
        reader = worksheet_reader(raw, only)
    else:
        reader = lambda panel, caption: figure_binding(raw, panel, caption)
    return reader, digest(raw)


def observe(args, fmt, selectors, measurement, fields, read=read_artifact):
    role, _, _, links = SPECS[fmt]
    path = getattr(args, role)
    require(path is not None, f"Proposal requires --{role}.")
    reader, rev = read(role, path)
    if fmt == WORD:
        target = reader(selectors["bookmark"])
    else:
        target = reader(selectors["panel_id"], selectors["caption_id"])
    revision = {role: rev}
    bound = {"target": target}
    require((args.worksheet is not None) == (measurement is not None),
            "Supply exactly the worksheet dependency named by this proposal.")
    if measurement is not None:
        rows, rev = read("worksheet", args.worksheet, measurement)
        bound["evidence"] = rows(measurement, fields, target, links)
        revision["worksheet"] = rev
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


def check(args, saved=None, read=read_artifact):
    ident, proposal = saved if saved is not None else read_proposal(args.proposal)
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
                                   sorted(evidence["cells"]) if evidence else [], read)
    except READ_ERRORS as exc:
        return dict(result, status="needs_review", detail=str(exc))
    result["checked_sha256"] = revision
    # An accepted replacement may already be present. Compare it under the SAME
    # object/worksheet preconditions; recognizing it is a readback, never a preview.
    verify = args.operation == "verify-text"
    if verify and choice != "accept":
        return dict(result, status="needs_review", detail="No accepted proposal for this text check.")
    readback = verify or (choice == "accept" and actual["target"][text_key] == proposal["replacement"])
    if readback:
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
    if readback:
        return dict(result, status="replacement_text_matches_selected_scope", readback=actual)
    if choice != "accept":
        return dict(result, status={"defer": "quiet_deferred", "decline": "quiet_declined"}[choice])
    return dict(result, status="fresh_preview", preview={"before": target[text_key],
                                                         "after": proposal["replacement"]})


class BatchItem(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        items = getattr(namespace, self.dest, None) or []
        items.append((option_string[2:], *values))
        setattr(namespace, self.dest, items)


def batch(args):
    from collections import Counter, defaultdict
    require(args.items, "Name at least one --recheck or --verify-text proposal/decision pair.")
    require(len(args.items) <= 100, "Batch limit: 100 individual checks per invocation.")
    snapshots = {}
    errors = {}

    def read(role, path, only=None):
        # One path per role, one immutable parse per invocation. Never memoize a verdict.
        key = role, path
        if key in errors:
            raise ValueError(errors[key])
        if key not in snapshots:
            try:
                snapshots[key] = read_artifact(role, path, limit=16 * 1024 * 1024)  # whole sheet
            except READ_ERRORS as exc:
                errors[key] = str(exc)
                raise
        return snapshots[key]

    results = []
    decisions = defaultdict(list)
    accepted = defaultdict(list)
    for i, (op, prop, dec) in enumerate(args.items, 1):
        try:
            saved = read_proposal(prop)
            require(saved[1]["format"] == WORD, "This batch accepts manuscript proposals only.")
            item = argparse.Namespace(operation=op, proposal=prop, decision=dec, manuscript=args.manuscript,
                                      worksheet=args.worksheet if "evidence" in saved[1]["bound"] else None)
            out = check(item, saved, read)
            decisions[out["proposal_id"]].append((i, out))
            if out["disposition"] == "accept":
                t = out["selection"]
                accepted[t["document_id"], t["paragraph_id"]].append((i, out))
        except READ_ERRORS + (TypeError, KeyError) as exc:
            out = {"status": "invalid_input", "operation": op, "detail": str(exc)}
        results.append({"item": i, "proposal_file": str(prop), "decision_file": str(dec), "result": out})

    def hold(row, code, group):
        row.setdefault("individual_status", row["status"])
        row.pop("preview", None)
        row.pop("readback", None)
        row["status"] = "needs_review"
        row.setdefault("batch_conflicts", []).append({"code": code, "items": [i for i, _ in group]})

    for group in decisions.values():
        if len({r["disposition"] for _, r in group}) > 1:
            for _, row in group:
                hold(row, "conflicting_dispositions", group)
    for group in accepted.values():
        if len({r["proposal_id"] for _, r in group}) > 1:
            # Even identical wording under a weaker evidence scope cannot silently supersede
            # a different, stale accepted proposal. Observational checks are not applications.
            for _, row in group:
                if row["operation"] == "recheck" and row.get("individual_status", row["status"]) in {
                    "fresh_preview", "replacement_text_matches_selected_scope"
                }:
                    hold(row, "competing_accepted_proposals", group)
    counts = Counter(row["result"]["status"] for row in results)
    attention = [row["item"] for row in results if row["result"]["status"] in {"invalid_input", "needs_review"}]
    return {"status": "items_need_attention" if attention else "items_reported",
            "counts": dict(counts), "attention_items": attention, "items": results,
            "scope": "Per-item checks on the file revisions read in this invocation; no batch approval or edits."}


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
    preview = sub.add_parser("recheck", help="Reread current artifacts: preview an accepted change still pending, or report its exact text already present.")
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
    many = sub.add_parser("batch", help="Check multiple individual manuscript decisions against the same current files.")
    many.add_argument("--manuscript", required=True, type=Path)
    many.add_argument("--worksheet", type=Path, help="Current CSV for evidence-bound items only.")
    for flag in ("--recheck", "--verify-text"):
        many.add_argument(flag, action=BatchItem, nargs=2, dest="items", type=Path, metavar=("PROPOSAL", "DECISION"),
                          help="One explicit proposal/decision pair; repeat in intended display order.")
    args = parser.parse_args()
    try:
        result = batch(args) if args.operation == "batch" else propose(args) if args.operation == "propose" else check(args)
    except READ_ERRORS + (TypeError, KeyError) as exc:
        result = {"status": "invalid_input", "detail": str(exc)}
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 2 if result.get("status") in {"invalid_input", "needs_review", "items_need_attention"} else 0


if __name__ == "__main__":
    sys.exit(main())
