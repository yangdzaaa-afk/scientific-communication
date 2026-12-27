#!/usr/bin/env python3
"""Validate explicit communication records; never infer or certify scientific facts."""
from __future__ import annotations
import argparse
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

MODES = {"replicate", "design", "review", "multi_format"}
STRENGTH = {"observed", "derived", "inferred", "hypothesis", "unknown"}
SOURCE = {"verified", "provided", "unknown"}
REVIEW = {"verified", "needs_revision", "unverified", "not_applicable"}
PROTECTED = ("subject", "metric", "value", "unit", "conditions", "strength", "scope", "evidence_ids")
NUMERIC = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?$")
# Exact conventional symbols, not a dimension/name inference engine. Case matters:
# e.g. the source quantity G or S is not the unit g or s.
_SIMPLE_UNITS = frozenset("V mV µV eV Hz s ms µs A mA µA nA F µF ohm Ω K °C Pa MPa kg g mg µg mol mmol µmol nmol m cm mm µm nm Å mL µL kJ".split())
UNIT_ONLY = _SIMPLE_UNITS | {u.lower() for u in _SIMPLE_UNITS}
_UNIT_ATOMS = _SIMPLE_UNITS | {"h", "min", "L", "W", "J"}
_ATOM = "|".join(map(re.escape, sorted(_UNIT_ATOMS, key=len, reverse=True)))
_POWER = r"(?:\^[+−-]?[0-9]+|[−-][0-9]+|[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)"
_UNIT_FACTOR = re.compile(rf"(?:{_ATOM})(?P<power>{_POWER})?")
_REFERENCE_UNIT = re.compile(r"(?:mV|V)\s+(?:vs\.?|versus)\s+(?:RHE|SHE|Ag/AgCl)")


def nonblank(x: Any) -> bool:
    return isinstance(x, str) and bool(x.strip())


def named_metric(x: Any) -> bool:
    if not nonblank(x):
        return False
    s = " ".join(x.split()).replace("μ", "µ")
    if not any(c.isalpha() for c in s) or s in UNIT_ONLY or _REFERENCE_UNIT.fullmatch(s):
        return False
    # A short ratio of uppercase variables can be a named observable (e.g. A/A).
    # Do not infer its meaning from symbols alone.
    if re.fullmatch(r"[A-Z]\s*/\s*[A-Z]", s):
        return True
    pieces = re.split(r"\s*[/·⋅*]\s*|\s+", s)
    factors = [_UNIT_FACTOR.fullmatch(p) for p in pieces]
    return not (all(factors) and (len(factors) > 1 or factors[0]["power"]))


def number_token(x: Any) -> str | None:
    """Only a whole decimal scalar, with ASCII or typographic minus (including E−n)."""
    if isinstance(x, bool) or not isinstance(x, (str, int, float, Decimal)):
        return None
    token = str(x).strip().replace("−", "-")
    return token if NUMERIC.fullmatch(token) else None


def equal_value(a: Any, b: Any) -> bool:
    left, right = number_token(a), number_token(b)
    if left is not None and right is not None:
        try:
            return Decimal(left) == Decimal(right)
        except InvalidOperation:
            return False
    return type(a) is type(b) and a == b


def equal_conditions(left: Any, right: Any) -> bool:
    """Compare JSON settings without treating the boolean false/true as the number 0/1."""
    if isinstance(left, bool) != isinstance(right, bool):
        return False
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(equal_conditions(left[k], right[k]) for k in left)
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(equal_conditions(x, y) for x, y in zip(left, right))
    return left == right


def issues_for(doc: Any) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    def add(code: str, field: str, detail: str, severity: str = "error") -> None:
        issues.append(dict(severity=severity, code=code, field=field, detail=detail))
    if not isinstance(doc, dict):
        add("bad_record", "$", "Expected a JSON object.")
        return issues
    if type(doc.get("schema_version")) is not int or doc.get("schema_version") != 1:
        add("schema_version", "schema_version", "Expected integer 1.")
    if doc.get("mode") not in MODES:
        add("bad_mode", "mode", "Choose one supported work mode.")
    for key in ("reader_question", "audience"):
        if not nonblank(doc.get(key)):
            add("missing_context", key, "Explicit reader context required for this structured record.")
    constraints = doc.get("constraints")
    if not isinstance(constraints, list) or any(not nonblank(x) for x in constraints):
        add("bad_constraints", "constraints", "List concrete constraints (or an empty list).")
    groups: dict[str, dict[str, dict[str, Any]]] = {}
    for key in ("sources", "claims", "representations", "reviews"):
        arr = doc.get(key, [] if key == "reviews" else None)
        mapped: dict[str, dict[str, Any]] = {}
        if not isinstance(arr, list):
            add("bad_list", key, "Expected an array of objects.")
            arr = []
        for i, val in enumerate(arr):
            pos = f"{key}[{i}]"
            if not isinstance(val, dict) or not nonblank(val.get("id")):
                add("missing_id", pos, "Require an explicit stable ID.")
                continue
            ident = val["id"]
            if ident in mapped:
                add("duplicate_id", pos, f"Duplicate ID {ident!r}; identity is ambiguous.")
                continue
            mapped[ident] = val
        groups[key] = mapped
    src, claims, reps, reviews = (groups[k] for k in ("sources", "claims", "representations", "reviews"))
    for name, val in src.items():
        if not nonblank(val.get("location")) or val.get("status") not in SOURCE:
            add("invalid_source", f"sources/{name}", "Require actual source location and explicit source status.")
    def links(key: str, val: Any, target: dict, *, empty_ok: bool = False) -> list[str]:
        if not isinstance(val, list) or any(not nonblank(x) for x in val):
            add("invalid_links", key, "Require an array of explicit stable IDs.")
            return []
        if len(set(val)) != len(val):
            add("duplicate_links", key, "Link IDs should be unique.")
        if not val and not empty_ok:
            add("missing_links", key, "No evidence/claim mapping; leave the claim or result unverified.", "warning")
        for item in val:
            if item not in target:
                add("unknown_link", key, f"Unresolved identifier {item!r}.")
        return val
    for name, val in claims.items():
        pos = f"claims/{name}"
        if not nonblank(val.get("subject")) or not named_metric(val.get("metric")):
            add("unidentified_claim", pos, "Require a named subject and metric; a unit alone is not a metric.")
        if val.get("strength") not in STRENGTH:
            add("bad_strength", pos, "State the observation/inference category explicitly.")
        if not nonblank(val.get("scope")):
            add("missing_scope", pos, "Record a scope/qualification instead of generalizing.")
        cond = val.get("conditions")
        explicit_map = isinstance(cond, dict) and bool(cond) and all(
            nonblank(k) and v is not None and (not isinstance(v, str) or nonblank(v)) for k, v in cond.items())
        if not nonblank(cond) and not explicit_map:
            add("missing_conditions", pos, "State conditions or explicitly say they are not supplied.")
        if number_token(val.get("value")) is not None and not nonblank(val.get("unit")):
            add("missing_unit", pos, "A numeric value requires a unit or explicit dimensionless label.")
        ev = links(f"{pos}/evidence_ids", val.get("evidence_ids"), src, empty_ok=val.get("strength") == "unknown")
        if val.get("strength") in ("observed", "derived", "inferred"):
            if not any(src.get(x, {}).get("status") in {"verified", "provided"} for x in ev):
                add("unsupported_evidence", pos, "No supplied or verified source for this stated claim; do not treat as established.", "warning")
            elif unknown := [x for x in ev if src.get(x, {}).get("status") == "unknown"]:
                add("unknown_linked_source", f"{pos}/evidence_ids",
                    f"Linked source status is unknown for {unknown!r}; check which part of the claim the available sources support.", "warning")
        if any(src.get(x, {}).get("status") == "provided" for x in ev):
            add("source_not_independently_verified", pos, "A provided source is not an independent verification.", "warning")
    primary = set()
    represented = set()
    for name, val in reps.items():
        pos = f"representations/{name}"
        for k in ("medium", "purpose", "evidence_location", "editability"):
            if not nonblank(val.get(k)):
                add("incomplete_representation", f"{pos}/{k}", "State the intended representation requirement or known limitation.")
        if val.get("priority") not in {"primary", "supporting"}:
            add("bad_priority", pos, "State primary or supporting purpose.")
        ids = links(f"{pos}/claim_ids", val.get("claim_ids"), claims)
        represented.update(ids)
        if val.get("priority") == "primary":
            primary.update(ids)
    for name in claims:
        if name not in represented:
            add("unmapped_claim", f"claims/{name}", "No stated representation; verify whether this is intended.", "warning")
    if reps and not primary:
        add("no_primary_mapping", "representations", "No primary claim mapping was stated.", "warning")
    # An explicit author's intended emphasis is distinct from which representation is given priority.
    # Never infer emphasis from color/area or from a free-form reader question.
    if "primary_claim_ids" in doc:
        intended = set(links("primary_claim_ids", doc["primary_claim_ids"], claims, empty_ok=doc.get("mode") == "replicate"))
        for ident in sorted(intended - primary):
            add("intended_primary_not_emphasized", f"claims/{ident}", "Author-stated primary claim lacks a primary representation; review the chosen emphasis.", "warning")
        for ident in sorted(primary - intended):
            add("unintended_primary_emphasis", f"claims/{ident}", "A primary representation emphasizes a claim not designated primary by the author; verify this choice.", "warning")
    for name, val in reviews.items():
        pos = f"reviews/{name}"
        if val.get("status") not in REVIEW or not nonblank(val.get("location")):
            add("invalid_review", pos, "Require issue status and location.")
        links(f"{pos}/intended_claim_ids", val.get("intended_claim_ids", []), claims, empty_ok=True)
        if val.get("status") == "needs_revision":
            add("open_review_issue", pos, f"Review at {val.get('location')} records an unresolved mismatch; consult its evidence and action.", "warning")
        elif val.get("status") == "unverified":
            add("unverified_review", pos, f"Review at {val.get('location')} is not yet verified; do not treat the check as completed.", "warning")
        if val.get("status") == "verified" and not nonblank(val.get("evidence")):
            add("unproved_review", pos, "The record must identify actual evidence for a verified status.")
    return issues


def report(doc: Any) -> dict[str, Any]:
    issues = issues_for(doc)
    return {"status": "invalid_record" if any(i["severity"] == "error" for i in issues) else "review_required" if issues else "structurally_valid", "issues": issues, "scope": "Explicit record structure only; no claim, artifact, source truth, author identity or human comprehension is independently certified."}


def _verified_review_changes(before: dict, after: dict) -> list[dict]:
    """Compare declared verification receipts, not editorial notes or the artifacts themselves."""
    def receipts(doc):
        return {r["id"]: {"location": r["location"], "intended_claim_ids": sorted(r.get("intended_claim_ids", [])),
                          "evidence": r["evidence"]} for r in doc.get("reviews", []) if r["status"] == "verified"}
    b, a = receipts(before), receipts(after)
    prior = {}
    for receipt in b.values():
        by_location = prior.setdefault(receipt["evidence"].strip(), {})
        by_location.setdefault(receipt["location"].strip(), set()).update(receipt["intended_claim_ids"])
    changes = []
    for ident in sorted(b.keys() | a.keys()):
        old, new = b.get(ident), a.get(ident)
        if old == new:
            continue
        item = {"review_id": ident, "kind": "verification_added" if old is None else
                "verification_withdrawn" if new is None else "verification_changed", "before": old, "after": new}
        # A shared report may already cover this location and all the requested claims.
        # A fresh, distinct evidence entry is not automatically accepted as scientifically true.
        if new and (known := prior.get(new["evidence"].strip())):
            loc = new["location"].strip()
            if loc not in known or not set(new["intended_claim_ids"]) <= known[loc]:
                item["recheck"] = "same_evidence_new_target"
        changes.append(item)
    return changes


def compare(before: Any, after: Any) -> dict[str, Any]:
    rb, ra = report(before), report(after)
    out: dict[str, Any] = {"before": rb, "after": ra, "changes": [], "scope": "Exact explicit saved claim IDs/fields only; a change may be valid with source and authorization, and absence of changes does not establish semantic equivalence of prose/artifacts."}
    if "invalid_record" in (rb["status"], ra["status"]):
        out["status"] = "invalid_record"
        return out
    b = {x["id"]: x for x in before["claims"]}
    a = {x["id"]: x for x in after["claims"]}
    for ident in sorted(b.keys() | a.keys()):
        if ident not in b or ident not in a:
            out["changes"].append({"claim_id": ident, "kind": "added" if ident in a else "removed", "before": b.get(ident), "after": a.get(ident)})
            continue
        for key in PROTECTED:
            old, new = b[ident].get(key), a[ident].get(key)
            if key == "value":
                same = equal_value(old, new)
            elif key == "conditions":
                same = equal_conditions(old, new)
            elif key == "evidence_ids":
                same = set(old) == set(new)
            else:
                same = old == new
            if not same:
                out["changes"].append({"claim_id": ident, "kind": "changed_field", "field": key, "before": old, "after": new})
    # A source with the same ID can have changed location/verification. Do not mask it.
    sb, sa = ({x["id"]: x for x in d["sources"]} for d in (before, after))
    for ident in sorted(sb.keys() | sa.keys()):
        if sb.get(ident) != sa.get(ident):
            out["changes"].append({"source_id": ident, "kind": "source_record_changed", "before": sb.get(ident), "after": sa.get(ident)})
    if before.get("constraints") != after.get("constraints"):
        out["changes"].append({"kind": "constraints_changed", "before": before.get("constraints"), "after": after.get("constraints")})
    # Presentation decisions can legitimately change without changing the facts; report separately.
    ra_rep, rb_rep = ({x["id"]: x for x in d["representations"]} for d in (after, before))
    pres = []
    for ident in sorted(ra_rep.keys() | rb_rep.keys()):
        old, new = rb_rep.get(ident), ra_rep.get(ident)
        if old is None or new is None:
            pres.append({"representation_id": ident, "kind": "representation_added" if old is None else "representation_removed", "before": old, "after": new})
            continue
        for key in ("claim_ids", "priority", "medium", "purpose", "evidence_location", "editability"):
            x, y = old.get(key), new.get(key)
            if (set(x) != set(y) if key == "claim_ids" else x != y):
                pres.append({"representation_id": ident, "kind": "representation_changed", "field": key, "before": x, "after": y})
    old_intent, new_intent = before.get("primary_claim_ids"), after.get("primary_claim_ids")
    if (old_intent is None) != (new_intent is None) or (old_intent is not None and new_intent is not None and set(old_intent) != set(new_intent)):
        pres.append({"kind": "author_stated_emphasis_changed", "before": old_intent, "after": new_intent})
    out["representation_changes"] = pres
    rev = _verified_review_changes(before, after)
    out["review_changes"] = rev
    out["status"] = "review_required" if (out["changes"] or pres or any("recheck" in r for r in rev)
                                          or rb["status"] == "review_required" or ra["status"] == "review_required") else "no_protected_differences"
    return out


def load(path: Path) -> Any:
    def unique(rows: list[tuple[str, Any]]) -> dict[str, Any]:
        out = {}
        for k,v in rows:
            if k in out:
                raise ValueError(f"duplicate JSON key: {k}")
            out[k] = v
        return out
    def reject_constant(v: str) -> Any:
        raise ValueError(f"non-finite JSON constant: {v}")
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique, parse_float=Decimal, parse_constant=reject_constant)


def _json_decimal(value: Any) -> float | str:
    # Retain ordinary JSON number receipts when they round-trip; otherwise
    # carry the exact endpoints as decimal text, never a rounded change.
    if not isinstance(value, Decimal):
        raise TypeError(f"Unsupported JSON value: {type(value).__name__}")
    approx = float(value)
    return approx if Decimal(str(approx)) == value else str(value)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="operation", required=True)
    v = sub.add_parser("validate"); v.add_argument("record", type=Path)
    c = sub.add_parser("compare"); c.add_argument("before", type=Path); c.add_argument("after", type=Path)
    args = ap.parse_args()
    try:
        result = report(load(args.record)) if args.operation == "validate" else compare(load(args.before), load(args.after))
    except (OSError, ValueError, TypeError) as exc:
        result = {"status": "invalid_record", "detail": str(exc)}
    # ASCII JSON escapes preserve scientific/Chinese text when stdout uses a legacy code page.
    utf8 = (sys.stdout.encoding or "").lower().replace("_", "-") in {"utf-8", "utf8", "utf-8-sig", "cp65001"}
    print(json.dumps(result, ensure_ascii=not utf8, indent=2, default=_json_decimal, allow_nan=False))
    return 2 if result["status"] in {"invalid_record", "review_required"} else 0


if __name__ == "__main__":
    sys.exit(main())
