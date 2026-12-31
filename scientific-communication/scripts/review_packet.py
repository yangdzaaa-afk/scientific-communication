#!/usr/bin/env python3
"""Review explicit text relationships across supplied manuscript artifacts; never edit them."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import zipfile
from xml.etree.ElementTree import ParseError

CHECKS = ("anchors", "response", "keys", "panels")
LEVELS = ("check_first", "inspect", "coverage")
READ_ERRORS = (OSError, UnicodeError, ValueError, zipfile.BadZipFile, ParseError, RuntimeError, KeyError)
LIMITS = ("Text locations, not scientific approval. Quotation presence does not answer a reviewer; "
          "a figure number is not panel evidence. No render, data, journal policy or edit was verified.")
UNASSESSED = ("No general manuscript/SI/caption comparison of sample counts, reported measurements or statistical uncertainty "
              "(e.g., SD versus 95% CI); a narrow reply check is not that audit. For one named result in two originals, "
              "use the separate compare_measurements.py check; see references/quantitative-pairs.md.")
SCOPES = {"panels":"explicit single-panel labels against a supplied facts record",
          "anchors":"explicit numbered figure/table text references",
          "response":"explicit revision quotations and recognized reply statements against located passages; not reviewer adequacy",
          "keys":"explicit written marker meanings for one identified figure, not image interpretation"}


def clip(value, limit=180):
    value = " ".join(str(value).split())
    return value if len(value) <= limit else value[:limit-1] + "…"


def ref(path, loc=None, excerpt=None):
    r = {"file": str(path)}
    if loc: r["location"] = str(loc)
    if excerpt: r["excerpt"] = clip(excerpt)
    return r


def distinct(paths):
    seen = set()
    for p in paths:
        if p is None: continue
        st = p.stat()
        if not p.is_file(): raise ValueError(f"not a regular file: {p}")
        inode = (st.st_dev, st.st_ino)
        if inode in seen: raise ValueError(f"same physical file in two roles: {p}")
        seen.add(inode)


def run(args):
    selected = set(args.check or ())
    requested = {"panels": bool(getattr(args, "panel_facts", None) or getattr(args, "panel_caption", None)
                                  or getattr(args, "panel_deck", None)),
                 "anchors": bool(args.main or args.si or args.captions),
                 "response": bool(args.reply or args.previous_main or args.previous_si),
                 "keys": bool(args.key_source or args.key_caption or args.legend_svg)}
    if not selected: selected = {k for k, v in requested.items() if v}
    cov = {k: {"state": "not_selected" if args.check else "not_supplied"} for k in CHECKS
           if k != "panels" or k in selected or requested[k]}
    items = []
    selected_response = None
    # Only current DOCX inputs consumed by both checks; not a global cache or a
    # shared paragraph extractor. In particular, response still reads table cells.
    shared = {p for p in (args.main,args.si) if p and p.suffix.lower()==".docx"} if args.reply and {"anchors","response"} <= selected else set()
    packages = {}

    def version(st):
        return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns

    def anchor_input(path, physical, st):
        if path not in shared:
            return physical.read_bytes()
        revision = version(st)
        with physical.open("rb") as h:
            if version(os.fstat(h.fileno())) != revision:
                raise ValueError(f"DOCX changed before reading {path}; rerun on stable files.")
            data = h.read(st.st_size+1)  # inventory already bounded st_size.
            if len(data)!=st.st_size or version(os.fstat(h.fileno()))!=revision:
                raise ValueError(f"DOCX changed while reading {path}; rerun on stable files.")
        packages[path] = (revision,data)
        return data  # anchors still hashes these exact bytes and applies its own parser.

    def response_input(path):
        if path not in packages:
            return response.source(path)
        revision,data = packages.pop(path)
        if version(path.stat())!=revision:
            raise ValueError(f"DOCX changed between checks: {path}; rerun on stable files.")
        observed = response.source(path,docx_bytes=data)
        if version(path.stat())!=revision:
            raise ValueError(f"DOCX changed during response inspection: {path}; rerun on stable files.")
        return observed

    def add(level, code, title, evidence=()):
        items.append({"priority": level, "check": name, "code": code, "message": title,
                      "evidence": list(evidence)})
    for name in CHECKS:
        if name not in selected: continue
        c = cov[name] = {"state": "checked", "scope":SCOPES[name], "limits": []}
        try:
            if name == "panels":
                if not (args.panel_facts and args.panel_caption):
                    raise ValueError("need both --panel-facts and --panel-caption")
                c["files_supplied"] = [str(args.panel_facts), str(args.panel_caption)]
                distinct([args.panel_facts, args.panel_caption])
                from review_panel_facts import compare
                compare(args.panel_facts, args.panel_caption, c, add, ref, getattr(args, "panel_deck", None))
            elif name == "anchors":
                pairs = [(k, p) for k, p in (("main", args.main), ("si", args.si)) if p]
                pairs.extend(("captions", p) for p in args.captions or ())
                if not pairs: raise ValueError("need a manuscript, SI or caption file")
                import audit_figure_anchors as anchors
                a = anchors.inventory(pairs,read_input=anchor_input) if shared else anchors.inventory(pairs)
                c.update(linked=len(a["linked_mentions"]), declarations=len(a["declarations"]))
                c["files"] = [r["file"] for r in a["files"]]
                absent = [r for r in ("main","si","captions") if r not in dict(pairs)]
                if absent: c["limits"].append("Only supplied roles were searched; not supplied: " + ", ".join(absent))
                for f in a["findings"]:
                    code = f["code"]
                    level = ("check_first" if code in ("no_declaration_in_supplied_text","multiple_declarations","ambiguous_target")
                             else "coverage" if code in ("input_error","limited_docx_coverage","no_checkable_mentions") else "inspect")
                    title = (f.get("label", "") + " " + code.replace("_"," ")).strip()
                    if f.get("other_labels_same_number"): title += "; distinct candidates: " + ", ".join(f["other_labels_same_number"])
                    if f.get("detail"): title += ": " + clip(f["detail"])
                    rows = f.get("locations") or ([f] if f.get("file") else [])
                    if code=="limited_docx_coverage":
                        if f.get("unlisted_locations"):title+=f"; {f['unlisted_locations']} additional locations outside the bounded list"
                        evidence=[{**ref(r["file"],r.get("location")), "coverage_reason":r["detail"]} if r.get("reason") else ref(r["file"])
                                  for r in rows]
                    else:evidence=[ref(r["file"], r.get("location"), r.get("excerpt")) for r in rows]
                    add(level, code, title, evidence)
                    if level == "coverage": c["state"] = "partial"
                for n in a["context_notes"]:
                    add("inspect", n["code"], "Layout-dependent reference; check the actual panel.",
                        [ref(n["file"], n["location"], n["cue"])])
                c["uncalled_labels_in_scope"] = len(a["uncalled_declarations_in_scope"])
                if a["status"] == "input_error" and not any("readable_lines_or_paragraphs" in f for f in a["files"]): c["state"] = "unavailable"
            elif name == "response":
                if not args.reply or not (args.main or args.si): raise ValueError("need reply and revised manuscript and/or SI")
                if (args.previous_main and not args.main) or (args.previous_si and not args.si):
                    raise ValueError("each previous version requires its matching revised file")
                paths = {k:p for k,p in (("main_after",args.main),("si_after",args.si),
                                          ("main_before",args.previous_main),("si_before",args.previous_si)) if p}
                c["files_supplied"]=[str(args.reply),*(str(p) for p in paths.values())]
                distinct([args.reply, *paths.values()])
                import review_response as response
                points = args.point or ()
                if points:
                    c["requested_points"] = points
                r = response.audit(response.source(args.reply), {k:response_input(p) for k,p in paths.items()}, points)
                if points:
                    selected_response = r
                    c["limits"].append("Reply scope: " + ", ".join(f"R{x}.{y}" for x,y in points) +
                                       f"; {r['selection']['other_letter_items_not_checked']} other letter item(s) not checked.")
                c["points"] = len(r["items"]); c["quotes"] = sum(len(i["checks"]) for i in r["items"])
                c["statements"] = sum(len(i.get("statement_evidence",[])) for i in r["items"])
                if not (c["quotes"] or c["statements"]):
                    c["state"]="partial"; c["limits"].append("No supported quotation or reply statement was bound; read the response directly.")
                for k in ("main", "si"):
                    if k+"_after" in paths and k+"_before" not in paths:
                        c["limits"].append(k+": no previous version; cannot establish newly added wording.")
                for w in r["letter_warnings"]:
                    add("inspect","letter_structure",w["reason"],[ref(args.reply,w["letter_location"],w.get("text"))])
                    c["state"]="partial"
                for k,n in r["omitted_blocks"].items():
                    if n: c["state"]="partial"; add("coverage","omitted_blocks",f"{n} unsupported block(s) not read.",[ref(paths[k])])
                for i in r["items"]:
                    label = f"Reviewer {i['reviewer'] or '?'} / point {i['comment']}"
                    letter = ref(args.reply, i["letter_location"], i["comment_text"])
                    if i["review"] == "missing_response":
                        add("check_first", "missing_response", label+": no response text in recognized section.", [letter])
                    elif i["review"] == "manual_answer_review" and not i.get("statement_evidence"):
                        add("inspect", "manual_answer_review", label+": assess the actual answer; no bound revision quotation.",
                            [letter, ref(args.reply,i["response_location"],i["response_text"])])
                    for card in i.get("statement_evidence",[]):
                        result=card["finding"]
                        if result=="matching_source_token": continue
                        ev=[ref(args.reply,card["letter_location"],card["statement"])]
                        for k,rows in card["source_evidence"].items():
                            if k in paths:
                                for row in rows:
                                    ev.append({**ref(paths[k],row["location"],row["text"]),"role":k,"source_token":row["token"]})
                        if result=="inspect_scope_or_missing_source": c["state"]="partial"
                        title=(label+f": {card['section']}, reply states {card['stated_token']}; "+
                               ("source token differs. Check identity and scope; neither value is certified."
                                if result=="different_source_token_inspect_scope" else "source correspondence needs review."))
                        if card.get("same_sentence_in_prior_section"):
                            title+=" The same wording was located in the supplied previous section."
                        add("inspect",result,title,ev)
                        if card.get("alignment"): items[-1]["alignment"]=card["alignment"]
                        if card.get("unparsed_related_text_in"): items[-1]["unparsed_related_text_in"]=card["unparsed_related_text_in"]
                    for q in i["unclassified_quotes"]:
                        add("inspect","unclassified_quote",label+": quotation is not an unambiguous completed revision.",
                            [ref(args.reply,q["letter_location"],q["quote"])])
                    for q in i["checks"]:
                        code=q["finding"]; ev=[ref(args.reply,q["letter_location"],q["quote"])]
                        for k,locs in q["locations"].items(): ev.extend(ref(paths[k],loc) for loc in locs)
                        target=q["target"]+"_after"
                        if target in paths and target not in q["locations"]: ev.append(ref(paths[target]))
                        se=q.get("section_evidence")
                        if code not in ("located_after_only","located_no_before_copy"):
                            if code in ("target_not_supplied","target_text_incomplete","located_before_incomplete"): c["state"]="partial"
                            add("coverage" if code=="target_not_supplied" else "check_first" if code in ("not_located_in_target","only_in_other_revised_file") else "inspect",
                                code, label+f": {q['target']}, "+code.replace("_"," "), ev)
                        if se and q["locations"].get(target) and se["check"]!="matching_heading":
                            heads=[h for h in se["nearest_preceding_heading"].values() if h and h["recognized_section"]
                                   and h["recognized_section"]!=se["named_in_reply"]]
                            note="; matching words occur under a reference-list heading" if any(h["recognized_section"]=="references" for h in heads) else ""
                            section_ev=ev+[ref(paths[target],loc,txt) for loc,txt in dict.fromkeys((h["location"],h["text"]) for h in heads)]
                            add("inspect",se["check"],label+": verify the stated section "+se["named_in_reply"]+note,section_ev)
            else:
                if not (args.key_source and args.key_caption):
                    raise ValueError("need independent author key source and explicit caption excerpt for the same single figure")
                c["files_supplied"] = [str(f) for f in (args.key_source,args.key_caption,args.legend_svg) if f]
                distinct([args.key_source,args.key_caption])
                import check_figure_key as keys
                def read(p):
                    with p.open("rb") as h: b=h.read(keys.MAX_BYTES+1)
                    if len(b)>keys.MAX_BYTES: raise ValueError(f"input exceeds 1 MB: {p}")
                    return b.decode("utf-8-sig")
                source, caption = read(args.key_source), read(args.key_caption)
                c["files"]=[str(args.key_source),str(args.key_caption)]
                layers=[("caption",args.key_caption,caption,None)]
                if args.legend_svg:
                    try:
                        distinct([args.key_source,args.key_caption,args.legend_svg])
                        svg, locations, limits = keys.written_svg_legend(args.legend_svg)
                        layers.append(("written_legend",args.legend_svg,svg,locations)); c["files"].append(str(args.legend_svg))
                        if limits: c["state"]="partial"; c["limits"].extend(limits)
                        mismatch=keys.cross_layer_identity(source,caption,svg)
                        if mismatch:
                            cap,leg=mismatch["caption"][0],mismatch["written_legend"][0]
                            node=locations[leg["line"]-1]["svg_text_id"]
                            add("inspect",mismatch["code"],mismatch["detail"],[
                                ref(args.key_caption,f"line {cap['line']}",cap["quote"]),
                                ref(args.legend_svg,f"SVG text {leg['line']}"+(f" #{node}" if node else ""),leg["quote"])])
                    except READ_ERRORS as e:
                        c["state"]="partial"; add("coverage","legend_unavailable",str(e),[ref(args.legend_svg)])
                else: c["limits"].append("No written SVG legend supplied; caption comparison only.")
                for layer,path,value,locs in layers:
                    z=keys.compare(source,value); c[layer]={"source_keys":z["source_definitions"],"delivered_keys":z["caption_definitions"]}
                    def pos(row,side):
                        n=row["line"]
                        if side=="source": return ref(args.key_source,f"line {n}",row["quote"])
                        where=(f"SVG text {n}" + (f" #{locs[n-1]['svg_text_id']}" if locs[n-1]["svg_text_id"] else "")) if locs is not None else f"line {n}"
                        return ref(path,where,row["quote"])
                    if not z["source_definitions"] or not z["caption_definitions"]:
                        # A rendered-only key is unexamined evidence, not a list of missing scientific marks.
                        code="no_explicit_written_legend" if layer=="written_legend" and not z["caption_definitions"] else "no_explicit_keys"
                        sample=[pos(row,side) for side,rows in z["unparsed"].items() for row in rows[:1]]
                        c["state"]="partial"; add("coverage",code,layer+": no explicit comparison available; inspect the original.",
                                                   [ref(args.key_source),ref(path),*sample])
                        continue
                    for f in z["findings"]:
                        if f["code"]=="literal_match": continue
                        ev=[pos(x,side) for side in ("source","caption") for x in f[side]]
                        add("check_first" if f["code"]=="assigned_another_key_meaning" else "inspect",f["code"],
                            f"{layer} ({f['scope']}): {f['key']}, "+f["code"].replace("_"," "),ev)
                    for side,rows in z["unparsed"].items():
                        for row in rows:
                            c["state"]="partial"
                            add("inspect","unparsed_binding",layer+": "+row["reason"],[pos(row,side)])
        except READ_ERRORS as e:
            c["state"]="unavailable"; add("coverage","cannot_run",str(e),[ref(f) for f in c.get("files_supplied",[])])
    # Keep concrete source discrepancies ahead of general layout/manual cues of the same priority.
    items.sort(key=lambda i:(LEVELS.index(i["priority"]),0 if i["code"]=="different_source_token_inspect_scope" else 1))
    blocked=any(k["state"] in ("partial","unavailable") for k in cov.values())
    status=("review_required" if any(i["priority"]!="coverage" for i in items) else
            "incomplete" if blocked or not selected else "no_flags_in_checked_subset")
    return {"status":status,"coverage":cov,"counts":dict(Counter(i["priority"] for i in items)),
            "findings":items,"not_assessed":UNASSESSED,"boundary":LIMITS,
            **({"selected_response": selected_response} if selected_response is not None else {})}


class Once(argparse.Action):
    def __call__(self, parser, args, value, option_string=None):
        if getattr(args, self.dest, None) is not None:
            parser.error(f"{option_string}: provide one explicitly identified file, not multiple alternatives")
        setattr(args,self.dest,value)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("main","si","reply","previous-main","previous-si","key-source","key-caption","legend-svg","panel-facts","panel-caption","panel-deck"):
        p.add_argument("--"+key,type=Path,metavar="FILE",action=Once)
    p.add_argument("--captions",type=Path,action="append",metavar="FILE",help="caption sheet(s) for text anchors; repeat for separate files")
    p.add_argument("--check",action="append",choices=CHECKS,help="explicit check, repeat if needed; otherwise infer from supplied roles")
    p.add_argument("--point",nargs=2,action="append",metavar=("REVIEWER","COMMENT"),
                   help="Check only this exact numbered response; other selected checks keep their full scope.")
    p.add_argument("--limit",type=int,default=8,help="default text finding limit; --json retains all compact findings")
    p.add_argument("--json",action="store_true")
    a=p.parse_args(argv)
    if a.point and (not a.reply or (a.check and "response" not in a.check)):
        p.error("--point requires --reply and a selected response check")
    if a.limit<1: p.error("--limit must be positive")
    if not any(getattr(a,k) for k in ("main","si","captions","reply","previous_main","previous_si","key_source","key_caption","legend_svg","panel_facts","panel_caption","panel_deck")) and not a.check:
        p.error("supply the available file roles, or explicitly select a check")
    r=run(a)
    if a.json: print(json.dumps(r,ensure_ascii=False,indent=2))
    else:
        print(r["status"])
        for name,c in r["coverage"].items():
            metrics=[f"{k}={c[k]}" for k in ("linked","declarations","points","quotes","statements","panels","compared","figure_identity","deck_identity") if k in c]
            metrics += [f"{k} keys={c[k]['source_keys']}/{c[k]['delivered_keys']} (source/delivered)"
                        for k in ("caption","written_legend") if k in c]
            print(name+": "+c["state"]+(" ("+", ".join(metrics)+")" if metrics else "")+
                  (" — "+"; ".join(c.get("limits",[])) if c.get("limits") else ""))
        if "selected_response" in r:
            # The full specialist report already contains every card. Keep positive
            # evidence bounded and separate from findings/exit status.
            match = next(((i, card) for i in r["selected_response"]["items"]
                          for card in i.get("statement_evidence", [])
                          if card["finding"] == "matching_source_token"), None)
            note = "Selected reply: answer adequacy not assessed."
            if match:
                i, card = match
                source = card["source_evidence"][card["target"] + "_after"][0]
                note += (f" Matched example: R{i['reviewer']}.{i['comment']} {card['kind'].replace('_', ' ')} "
                         f"{source['token']} (reply {card['letter_location']}; "
                         f"revised {card['target']}, {card['section']}, {source['location']}).")
            print(note)
        for i in r["findings"][:a.limit]:
            print(f"[{i['priority']}] {i['check']}: {i['message']}")
            for v in i["evidence"][:3]:
                print("  "+(v["role"]+" " if v.get("role") else "")+v["file"]+(" / "+v["location"] if v.get("location") else "")+
                      (" [token "+str(v["source_token"])+"]" if "source_token" in v else "")+(": "+v["excerpt"] if v.get("excerpt") else "")+(" — "+v["coverage_reason"] if v.get("coverage_reason") else ""))
            if len(i["evidence"])>3: print(f"  +{len(i['evidence'])-3} more location(s), use --json")
        if len(r["findings"])>a.limit: print(f"{len(r['findings'])-a.limit} additional finding(s); use --json.")
        print("Not assessed: "+UNASSESSED)
        print("Findings are observations, not counts of independent defects. "+LIMITS)
    return 0 if r["status"]=="no_flags_in_checked_subset" else 2

if __name__=="__main__":
    sys.dont_write_bytecode=True
    raise SystemExit(main())
