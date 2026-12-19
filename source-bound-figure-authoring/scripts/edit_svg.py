#!/usr/bin/env python3
"""Source-preserving edit of an existing SVG.

Reads an edit plan (work/edit_plan.json) and applies only the requested operations
(replace_text / set_attr / add_text / move) to targeted elements, leaving every other
element byte-for-byte equivalent (checked by canonical element comparison). Writes the
edited SVG, <output>/change_log.json and <work>/edit_report.json. Exit 1 if any target
is missing (nothing is silently changed).

Edit plan:
{"edits":[
  {"op":"replace_text","target":{"id":"label-x"} | {"text":"old label"},"new":"new label","reason":"..."},
  {"op":"set_attr","target":{"id":"bar-1"},"attr":"fill","value":"#4C78A8","reason":"..."},
  {"op":"add_text","target":{"layer":"layer-labels"},"x":100,"y":200,"text":"note","id":"ann-1","size":12,"reason":"..."},
  {"op":"move","target":{"id":"label-x"},"dx":10,"dy":-4,"reason":"..."}
]}
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mllib_fig as L  # noqa: E402
import svg_model as M  # noqa: E402


def canon(el):
    attrs = tuple(sorted((M.local(k), str(v)) for k, v in el.attrib.items()))
    txt = " ".join((el.text or "").split())
    return (M.local(el.tag), attrs, txt)


def find_target(root, target):
    if not isinstance(target, dict):
        return None
    tid = target.get("id")
    if tid:
        for el in M.walk(root, skip_defs=False):
            if el.get("id") == tid:
                return el
        return None
    txt = target.get("text")
    if txt is not None:
        want = " ".join(str(txt).split())
        for el in M.walk(root, skip_defs=False):
            if M.local(el.tag) == "text" and " ".join("".join(el.itertext()).split()) == want:
                return el
    return None


def text_el(el):
    if el is None:
        return None
    if M.local(el.tag) == "text":
        return el
    for c in el.iter():
        if M.local(c.tag) == "text":
            return c
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-svg", required=True)
    ap.add_argument("--edit-plan", default="")
    ap.add_argument("--output-svg", required=True)
    ap.add_argument("--log", default="")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp_svg = Path(a.input_svg)
    out_svg = Path(a.output_svg)
    work = Path(a.work)
    log_path = Path(a.log) if a.log else out_svg.parent / "change_log.json"
    plan = L.read_json(a.edit_plan)
    if not isinstance(plan, dict) or not isinstance(plan.get("edits"), list):
        print("ERROR: edit plan missing or has no edits list")
        return 2
    root, _ = M.parse_svg(inp_svg)
    before = [canon(el) for el in M.walk(root, skip_defs=False)]
    before_counter = collections.Counter(before)
    target_ids = set()
    allowed_before = collections.Counter()
    edits = []
    failed = False
    for i, ed in enumerate(plan["edits"]):
        op = str(ed.get("op") or "").lower()
        rec = {"index": i, "op": op, "target": ed.get("target"), "reason": ed.get("reason", ""),
               "before": None, "after": None, "status": "failed", "error": ""}
        if op == "add_text":
            layer_name = (ed.get("target") or {}).get("layer") or "layer-labels"
            parent = None
            for el in M.walk(root, skip_defs=False):
                if el.get("id") == layer_name and M.local(el.tag) == "g":
                    parent = el
                    break
            if parent is None:
                parent = root
            attrs = {"id": ed.get("id") or f"ann-{i + 1}", "x": str(ed.get("x", 20)), "y": str(ed.get("y", 20)),
                     "font-family": ed.get("font_family", "DejaVu Sans, Arial, Helvetica, sans-serif"),
                     "font-size": str(ed.get("size", 12)), "fill": ed.get("fill", "#111111")}
            if ed.get("anchor"):
                attrs["text-anchor"] = str(ed["anchor"])
            sref = ed.get("source_ref")
            if isinstance(sref, dict) and sref.get("source_id") and sref.get("block_id"):
                attrs["data-source"] = f"{sref['source_id']}:{sref['block_id']}"
            new_el = ET.SubElement(parent, "{http://www.w3.org/2000/svg}text", attrs)
            new_el.text = str(ed.get("text", ""))
            rec.update({"before": None, "after": ed.get("text", ""), "status": "applied",
                        "id": attrs["id"]})
            target_ids.add(id(new_el))
            edits.append(rec)
            continue
        el = find_target(root, ed.get("target"))
        if el is None:
            rec["error"] = f"target not found: {ed.get('target')!r}"
            edits.append(rec)
            failed = True
            continue
        target_ids.add(id(el))
        allowed_before[canon(el)] += 1
        if op == "replace_text":
            tel = text_el(el)
            if tel is None:
                rec["error"] = "target has no <text>"
                edits.append(rec)
                failed = True
                continue
            old = "".join(tel.itertext())
            if "new" not in ed:
                rec["error"] = "missing new text"
                edits.append(rec)
                failed = True
                continue
            M.set_element_text(tel, str(ed["new"]))
            rec.update({"before": old, "after": str(ed["new"]), "status": "applied"})
        elif op == "set_attr":
            attr = str(ed.get("attr") or "")
            if not attr:
                rec["error"] = "missing attr"
                edits.append(rec)
                failed = True
                continue
            old = M.get_attr(el, attr)
            M.set_attr(el, attr, ed.get("value"))
            rec.update({"before": old, "attr": attr, "after": ed.get("value"), "status": "applied"})
        elif op == "move":
            dx, dy = float(ed.get("dx", 0)), float(ed.get("dy", 0))
            tf = M.get_attr(el, "transform")
            new_tf = (f"{tf} " if tf else "") + f"translate({dx:g},{dy:g})"
            M.set_attr(el, "transform", new_tf)
            rec.update({"before": tf, "after": new_tf, "status": "applied"})
        else:
            rec["error"] = f"unsupported op {op!r}"
        if rec["status"] != "applied":
            failed = True
        edits.append(rec)
    # --------------------------------------------------------- preservation
    after = [canon(el) for el in M.walk(root, skip_defs=False)]
    after_counter = collections.Counter(after)
    # elements that we were allowed to change: targeted elements' original canonical forms
    targeted_originals = collections.Counter()
    for el in M.walk(root, skip_defs=False):
        if id(el) in target_ids:
            pass
    # Recompute original targeted canonicals from before list is impossible by identity after edits,
    # so subtract exactly the before entries that changed: compare counters.
    changed = before_counter - after_counter
    unexpected = changed - allowed_before
    missing = []
    for c, k in (unexpected or collections.Counter()).items():
        if k > 0:
            missing.extend([list(c)] * k)
    preserved_ok = not failed and not missing
    report = {"input_svg": str(inp_svg), "output_svg": str(out_svg), "ok": preserved_ok, "failed": failed,
              "n_original_elements": len(before), "n_after_elements": len(after),
              "changed_or_removed": missing[:50], "n_changed": len(missing),
              "edits_applied": sum(1 for e in edits if e["status"] == "applied"),
              "preserved_missing": [m for m in missing][:50]}
    change_log = {"input_svg": str(inp_svg.name), "output_svg": str(out_svg.name), "edits": edits,
                  "preserved": {"original_elements": len(before), "after_elements": len(after),
                                "unchanged_elements": len(before) - len(missing) if not failed else 0,
                                "changed_or_removed": missing[:50], "allowed_changed": sum(allowed_before.values()),
                                "ok": preserved_ok},
                  "ok": preserved_ok}
    L.write_json(log_path, change_log)
    L.write_json(work / "edit_report.json", report)
    if failed:
        print("RESULT: FAIL — one or more edits could not be applied (output not written)")
        for e in edits:
            if e["status"] != "applied":
                print("  ERROR edit", e["index"], e["op"], e["error"])
        return 1
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    M.write_svg(root, out_svg)
    print(f"edits applied: {report['edits_applied']}; elements {report['n_original_elements']} -> {report['n_after_elements']}; "
          f"changed/removed: {len(missing)}; preservation ok={preserved_ok}")
    if missing:
        print("CHANGED (allowed only for targeted elements):", missing[:8])
    print("RESULT:", "PASS" if preserved_ok else "FAIL")
    return 0 if preserved_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
