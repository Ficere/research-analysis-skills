"""SVG inventory, source-preserving edits and primitive round-trip.

The editor supports a small, auditable edit plan (work/edit_plan.json):
  replace_text / set_text / set_attr / remove / add_text on elements selected by
  {"id": ...} or any attribute match (e.g. {"data-role": "data-bar", "data-series": "A"}).
Every element that is not selected by an operation must stay byte-identical; the
report lists changed element indices so a reviewer can audit the edit.
"""
from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from figlib import Canvas, hex_to_rgb, text_width as _font_w

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def _local(tag):
    return tag.split("}")[-1]


def parse_svg(path):
    tree = ET.parse(str(path))
    root = tree.getroot()
    return tree, root


def _num(v, default=0.0):
    try:
        return float(re.sub(r"[a-zA-Z%]+$", "", str(v)))
    except (TypeError, ValueError):
        return default


def inventory(path):
    path = Path(path)
    tree, root = parse_svg(path)
    data = {"path": path.name, "bytes": path.stat().st_size, "width": root.get("width"), "height": root.get("height"),
            "viewBox": root.get("viewBox"), "element_count": 0, "texts": [], "ids": [], "data_attrs": [],
            "colors": {}, "has_image": False, "has_path": False, "tags": {}}
    for el in root.iter():
        tag = _local(el.tag)
        data["tags"][tag] = data["tags"].get(tag, 0) + 1
        if tag in ("svg", "defs", "metadata", "title", "desc"):
            continue
        data["element_count"] += 1
        if tag == "image":
            data["has_image"] = True
        if tag == "path":
            data["has_path"] = True
        if el.get("id"):
            data["ids"].append(el.get("id"))
        for k, v in el.attrib.items():
            if k.startswith("data-"):
                data["data_attrs"].append({"el": tag, "attr": k, "value": v})
            if k in ("fill", "stroke", "stop-color") and v and v.startswith("#"):
                data["colors"][v] = data["colors"].get(v, 0) + 1
        if tag == "text":
            txt = "".join(el.itertext()).strip()
            data["texts"].append({"text": txt, "x": el.get("x"), "y": el.get("y"), "size": el.get("font-size"),
                                  "anchor": el.get("text-anchor"), "id": el.get("id"),
                                  "data": {k: v for k, v in el.attrib.items() if k.startswith("data-")}})
    return data


def _matches(el, sel):
    if not sel:
        return False
    for k, v in sel.items():
        if k == "tag":
            if _local(el.tag) != v:
                return False
        elif str(el.get(k)) != str(v):
            return False
    return True


def _snapshot(root):
    snaps = []
    for el in root.iter():
        if _local(el.tag) in ("svg", "defs", "metadata"):
            continue
        snaps.append(ET.tostring(el, encoding="unicode"))
    return snaps


def apply_edit_plan(svg_path, plan, out_svg):
    tree, root = parse_svg(svg_path)
    before = _snapshot(root)
    tree2 = copy.deepcopy(tree)
    root2 = tree2.getroot()
    ops = plan.get("operations") or []
    log = []
    all_elements = [e for e in root2.iter() if _local(e.tag) not in ("svg", "defs", "metadata")]
    for i, op in enumerate(ops):
        kind = op.get("op")
        sel = op.get("select")
        targets = [e for e in all_elements if _matches(e, sel)] if sel else []
        if kind == "replace_text":
            old, new = str(op.get("old", "")), str(op.get("new", ""))
            n = 0
            scope = targets if sel else all_elements
            for e in scope:
                if _local(e.tag) != "text":
                    continue
                cur = "".join(e.itertext())
                if old and old in cur:
                    if op.get("all", False):
                        nxt = cur.replace(old, new)
                        e.text = nxt
                        for c in list(e):
                            e.remove(c)
                        n += 1
                    else:
                        if n == 0:
                            e.text = cur.replace(old, new, 1)
                            for c in list(e):
                                e.remove(c)
                            n += 1
                elif old == "" and new:
                    e.text = new
                    n += 1
            log.append({"op": i, "kind": kind, "matched": n, "old": old, "new": new})
        elif kind == "set_text":
            n = 0
            for e in targets:
                if _local(e.tag) == "text":
                    e.text = str(op.get("text", ""))
                    for c in list(e):
                        e.remove(c)
                    n += 1
            log.append({"op": i, "kind": kind, "matched": n, "text": op.get("text")})
        elif kind == "set_attr":
            n = 0
            for e in targets:
                for k, v in (op.get("attrs") or {}).items():
                    e.set(k, str(v))
                n += 1
            log.append({"op": i, "kind": kind, "matched": n, "attrs": op.get("attrs")})
        elif kind == "remove":
            n = 0
            for parent in root2.iter():
                for child in list(parent):
                    if _matches(child, sel):
                        parent.remove(child)
                        n += 1
            all_elements = [e for e in root2.iter() if _local(e.tag) not in ("svg", "defs", "metadata")]
            log.append({"op": i, "kind": kind, "matched": n})
        elif kind == "reflow_legend":
            # shift legend items right so a longer label does not overlap the next swatch/label
            items = [e for e in root2.iter() if e.get("data-role") in ("legend-swatch", "legend-label")]
            rows = []
            for e in sorted(items, key=lambda e: _num(e.get("y"), 0)):
                y = _num(e.get("y"), 0)
                placed = False
                for row in rows:
                    if abs(row["y"] - y) <= 10:
                        row["els"].append(e)
                        placed = True
                        break
                if not placed:
                    rows.append({"y": y, "els": [e]})
            n = 0
            for row in rows:
                els = sorted(row["els"], key=lambda e: _num(e.get("x"), 0))
                right_edge = None
                for e in els:
                    x = _num(e.get("x"), 0)
                    role = e.get("data-role")
                    if right_edge is not None and x < right_edge:
                        dx = right_edge - x
                        e.set("x", f"{x + dx:.2f}")
                        x += dx
                        n += 1
                    if role == "legend-swatch":
                        right_edge = x + _num(e.get("width"), 11) + 5
                    else:
                        right_edge = x + _font_w("".join(e.itertext()), _num(e.get("font-size"), 10)) + 14
            log.append({"op": i, "kind": kind, "matched": n})
        elif kind == "add_text":
            x, y = _num(op.get("x"), 20), _num(op.get("y"), 20)
            e = ET.SubElement(root2, f"{{{SVG_NS}}}text", {
                "x": str(x), "y": str(y), "font-size": str(op.get("size", 10)), "fill": op.get("fill", "#111111"),
                "font-family": "Helvetica, Arial, sans-serif", "data-role": op.get("role", "edit-note")})
            e.text = str(op.get("text", ""))
            log.append({"op": i, "kind": kind, "matched": 1, "text": op.get("text")})
        else:
            log.append({"op": i, "kind": kind, "matched": 0, "error": "unknown op"})
    after = _snapshot(root2)
    # preservation: compute changed set by diff of serialized elements (aligned by position/tag)
    changed = []
    max_n = max(len(before), len(after))
    for k in range(max_n):
        b = before[k] if k < len(before) else None
        a = after[k] if k < len(after) else None
        if b != a:
            changed.append(k)
    out_svg = Path(out_svg)
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    tree2.write(str(out_svg), encoding="utf-8", xml_declaration=True)
    return {"source_svg": str(svg_path), "output_svg": str(out_svg), "operations": log,
            "elements_before": len(before), "elements_after": len(after),
            "changed_elements": len(changed), "changed_indices": changed[:200],
            "preservation_rule": "every element not selected by an operation must be byte-identical"}


# ---------------------------------------------------------------- SVG -> Canvas (for PNG/PDF export of edited SVG)
_TRANS_RE = re.compile(r"(translate|scale|rotate|matrix)\s*\(([^)]*)\)")


def _parse_transform(s):
    out = []
    for m in _TRANS_RE.finditer(s or ""):
        out.append((m.group(1), [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", m.group(2))]))
    return out


def _apply_pt(x, y, transforms):
    for kind, vals in transforms:
        if kind == "translate":
            tx = vals[0] if vals else 0
            ty = vals[1] if len(vals) > 1 else 0
            x, y = x + tx, y + ty
        elif kind == "scale":
            sx = vals[0] if vals else 1
            sy = vals[1] if len(vals) > 1 else sx
            x, y = x * sx, y * sy
        elif kind == "rotate":
            import math
            ang = math.radians(vals[0]) if vals else 0
            cx = vals[1] if len(vals) > 2 else 0
            cy = vals[2] if len(vals) > 2 else 0
            dx, dy = x - cx, y - cy
            x = cx + dx * math.cos(ang) - dy * math.sin(ang)
            y = cy + dx * math.sin(ang) + dy * math.cos(ang)
    return x, y


def svg_to_canvas(svg_path):
    tree, root = parse_svg(svg_path)
    vb = (root.get("viewBox") or "").replace(",", " ").split()
    if len(vb) == 4:
        W, H = float(vb[2]), float(vb[3])
    else:
        W = _num(root.get("width"), 800)
        H = _num(root.get("height"), 600)
    cv = Canvas(W, H, background="#FFFFFF")
    skipped = {"path": 0, "image": 0, "other": 0}

    def style_of(el):
        st = el.get("style") or ""
        d = {}
        for part in st.split(";"):
            if ":" in part:
                k, v = part.split(":", 1)
                d[k.strip()] = v.strip()
        return d

    def walk(el, transforms):
        tag = _local(el.tag)
        if tag in ("defs", "metadata", "title", "desc"):
            return
        tr = list(transforms)
        if el.get("transform"):
            tr = tr + _parse_transform(el.get("transform"))
        if tag == "g" or tag == "svg":
            for c in el:
                walk(c, tr)
            return
        st = style_of(el)
        fill = el.get("fill") or st.get("fill") or "#000000"
        stroke = el.get("stroke") or st.get("stroke") or "none"
        sw = _num(el.get("stroke-width") or st.get("stroke-width"), 1.0)
        if tag == "rect":
            x, y = _apply_pt(_num(el.get("x")), _num(el.get("y")), tr)
            w, h = _num(el.get("width")), _num(el.get("height"))
            cv.rect(x, y, w, h, fill=fill, stroke=stroke, sw=sw, rx=_num(el.get("rx")))
        elif tag == "line":
            x1, y1 = _apply_pt(_num(el.get("x1")), _num(el.get("y1")), tr)
            x2, y2 = _apply_pt(_num(el.get("x2")), _num(el.get("y2")), tr)
            cv.line(x1, y1, x2, y2, stroke=stroke if stroke != "none" else "#000000", sw=sw)
        elif tag in ("polyline", "polygon"):
            nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", el.get("points") or "")]
            pts = []
            for i in range(0, len(nums) - 1, 2):
                pts.append(_apply_pt(nums[i], nums[i + 1], tr))
            if tag == "polygon":
                cv.polygon(pts, fill=fill, stroke=stroke, sw=sw)
            else:
                cv.polyline(pts, stroke=stroke if stroke != "none" else "#000000", sw=sw, fill="none")
        elif tag in ("circle", "ellipse"):
            cx, cy = _apply_pt(_num(el.get("cx")), _num(el.get("cy")), tr)
            r = _num(el.get("r"), 0) if tag == "circle" else max(_num(el.get("rx"), 0), _num(el.get("ry"), 0))
            cv.circle(cx, cy, r, fill=fill, stroke=stroke, sw=sw)
        elif tag == "text":
            x, y = _apply_pt(_num(el.get("x")), _num(el.get("y")), tr)
            rotate = 0.0
            for kind, vals in _parse_transform(el.get("transform") or ""):
                if kind == "rotate" and vals:
                    rotate = vals[0]
            anchor = el.get("text-anchor") or "start"
            weight = el.get("font-weight") or "normal"
            size = _num(el.get("font-size"), 11.0)
            txt = "".join(el.itertext())
            cv.text(x, y, txt, size=size, fill=fill if fill != "none" else "#111111", anchor=anchor,
                    weight="bold" if str(weight) in ("bold", "700", "800", "900") else "normal",
                    rotate=rotate, family=el.get("font-family") or "")
        elif tag == "path":
            # handle axis-aligned rectangles encoded as M x y H x2 V y2 H x Z (common in SVG editors)
            d = el.get("d") or ""
            if re.match(r"^\s*[Mm]", d) and len(re.findall(r"[A-Za-z]", d)) <= 5 and "C" not in d and "c" not in d:
                nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", d)]
                if len(nums) >= 4:
                    xs = nums[0::2]
                    ys = nums[1::2]
                    x0, y0 = min(xs), min(ys)
                    w, h = max(xs) - x0, max(ys) - y0
                    if w > 0 and h > 0:
                        x0, y0 = _apply_pt(x0, y0, tr)
                        cv.rect(x0, y0, w, h, fill=fill, stroke=stroke, sw=sw)
                    else:
                        skipped["path"] += 1
                else:
                    skipped["path"] += 1
            else:
                skipped["path"] += 1
        elif tag == "image":
            skipped["image"] += 1
        elif tag not in ("style", "clipPath", "linearGradient", "radialGradient", "stop", "use", "symbol", "pattern", "marker"):
            skipped["other"] += 1

    for child in root:
        walk(child, [])
    return cv, skipped


def set_attr_on_svg(svg_path, out_svg, attrs, select=None):
    """Helper: set attributes on matching elements (or root) and write back."""
    tree, root = parse_svg(svg_path)
    if not select:
        for k, v in attrs.items():
            root.set(k, str(v))
    else:
        for e in root.iter():
            if _matches(e, select):
                for k, v in attrs.items():
                    e.set(k, str(v))
    Path(out_svg).parent.mkdir(parents=True, exist_ok=True)
    tree.write(str(out_svg), encoding="utf-8", xml_declaration=True)


def main():
    import argparse
    import json
    ap = argparse.ArgumentParser()
    ap.add_argument("--inspect", default="")
    a = ap.parse_args()
    if a.inspect:
        print(json.dumps(inventory(a.inspect), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
