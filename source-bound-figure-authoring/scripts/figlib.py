#!/usr/bin/env python3
"""SVG scene builder for source-bound scientific figures (stdlib only).

Layers (all real <g id="layer-..."> groups, editable <text>, data-* attributes):
  layer-background, layer-panels, layer-diagram-edges, layer-diagram-nodes,
  layer-chart-axes, layer-chart-data, layer-labels, layer-legend, layer-sources

Every scientific entity/edge/chart datum gets a data-source attribute pointing to
a source block or data cell so the provenance manifest can be checked against the SVG.
"""
from __future__ import annotations

import math
import re
import xml.sax.saxutils as sx

PALETTE = ["#4C78A8", "#F58518", "#54A24B", "#E45756", "#72B7B2", "#B279A2", "#EECA3B", "#9D755D"]
FONT = "DejaVu Sans, Arial, Helvetica, sans-serif"


def esc(s) -> str:
    return sx.escape(str(s if s is not None else ""), {'"': "&quot;"})


def fmt_num(v):
    if v is None or v == "":
        return ""
    try:
        f = float(v)
    except Exception:
        return str(v)
    if f == int(f):
        return str(int(f))
    return f"{f:.4g}"


class Canvas:
    def __init__(self, width=1400, height=900, title="", subtitle="", width_attr=None, height_attr=None):
        self.width, self.height = int(width), int(height)
        self.title, self.subtitle = title, subtitle
        self.layers = {}
        self.order = []
        self.ids = set()
        self.extra_meta = []
        for name in ("layer-background", "layer-panels", "layer-diagram-edges", "layer-diagram-nodes",
                     "layer-chart-axes", "layer-chart-data", "layer-labels", "layer-legend", "layer-sources"):
            self.layer(name)

    def layer(self, name):
        if name not in self.layers:
            self.layers[name] = []
            self.order.append(name)
        return self.layers[name]

    def add(self, layer, svg):
        self.layer(layer).append(svg)
        return svg

    def _uniq(self, wanted, prefix):
        if wanted and wanted not in self.ids:
            self.ids.add(wanted)
            return wanted
        i = 1
        while f"{prefix}-{i}" in self.ids:
            i += 1
        gid = f"{prefix}-{i}"
        self.ids.add(gid)
        return gid

    # ------------------------------------------------------------- primitives
    def rect(self, layer, x, y, w, h, fill="#ffffff", stroke="none", sw=1, rx=0, id=None, attrs=None, opacity=None):
        gid = self._uniq(id, "rect")
        a = [f'id="{esc(gid)}"', f'x="{x:.2f}"', f'y="{y:.2f}"', f'width="{w:.2f}"', f'height="{h:.2f}"',
             f'fill="{esc(fill)}"', f'stroke="{esc(stroke)}"', f'stroke-width="{sw}"']
        if rx:
            a.append(f'rx="{rx}"')
        if opacity is not None:
            a.append(f'opacity="{opacity}"')
        for k, v in (attrs or {}).items():
            if v is not None:
                a.append(f'{k}="{esc(v)}"')
        self.add(layer, f"<rect {' '.join(a)}/>")
        return gid

    def text(self, layer, x, y, txt, size=14, anchor="start", weight="normal", fill="#111111",
             id=None, attrs=None, family=FONT, opacity=None):
        gid = self._uniq(id, "text")
        a = [f'id="{esc(gid)}"', f'x="{x:.2f}"', f'y="{y:.2f}"', f'font-family="{esc(family)}"',
             f'font-size="{size}"', f'text-anchor="{anchor}"', f'font-weight="{weight}"',
             f'fill="{esc(fill)}"']
        if opacity is not None:
            a.append(f'opacity="{opacity}"')
        for k, v in (attrs or {}).items():
            if v is not None:
                a.append(f'{k}="{esc(v)}"')
        self.add(layer, f"<text {' '.join(a)}>{esc(txt)}</text>")
        return gid

    def line(self, layer, x1, y1, x2, y2, stroke="#333333", sw=1.6, dash=None, id=None, attrs=None, marker_end=None):
        gid = self._uniq(id, "line")
        a = [f'id="{esc(gid)}"', f'x1="{x1:.2f}"', f'y1="{y1:.2f}"', f'x2="{x2:.2f}"', f'y2="{y2:.2f}"',
             f'stroke="{esc(stroke)}"', f'stroke-width="{sw}"']
        if dash:
            a.append(f'stroke-dasharray="{dash}"')
        if marker_end:
            a.append(f'marker-end="url(#{esc(marker_end)})"')
        for k, v in (attrs or {}).items():
            if v is not None:
                a.append(f'{k}="{esc(v)}"')
        self.add(layer, f"<line {' '.join(a)}/>")
        return gid

    def circle(self, layer, cx, cy, r, fill="#333", stroke="none", sw=1, id=None, attrs=None):
        gid = self._uniq(id, "circle")
        a = [f'id="{esc(gid)}"', f'cx="{cx:.2f}"', f'cy="{cy:.2f}"', f'r="{r:.2f}"',
             f'fill="{esc(fill)}"', f'stroke="{esc(stroke)}"', f'stroke-width="{sw}"']
        for k, v in (attrs or {}).items():
            if v is not None:
                a.append(f'{k}="{esc(v)}"')
        self.add(layer, f"<circle {' '.join(a)}/>")
        return gid

    def polyline(self, layer, pts, stroke="#4C78A8", sw=2.4, fill="none", dash=None, id=None, attrs=None):
        gid = self._uniq(id, "polyline")
        p = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
        a = [f'id="{esc(gid)}"', f'points="{p}"', f'fill="{esc(fill)}"', f'stroke="{esc(stroke)}"',
             f'stroke-width="{sw}"']
        if dash:
            a.append(f'stroke-dasharray="{dash}"')
        for k, v in (attrs or {}).items():
            if v is not None:
                a.append(f'{k}="{esc(v)}"')
        self.add(layer, f"<polyline {' '.join(a)}/>")
        return gid

    def to_svg(self) -> str:
        defs = (
            '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            '<path d="M 0 0 L 10 5 L 0 10 z" fill="#333333"/></marker>'
            '<marker id="arrow-activate" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            '<path d="M 0 0 L 10 5 L 0 10 z" fill="#2F6E3B"/></marker>'
        )
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
                 f'viewBox="0 0 {self.width} {self.height}">',
                 f"<title>{esc(self.title)}</title>",
                 "<desc>Editable scientific figure: layered groups, real text elements, data-source attributes on every entity, edge and data mark.</desc>",
                 f"<defs>{defs}</defs>"]
        for name in self.order:
            elems = self.layers[name]
            if not elems:
                continue
            parts.append(f'<g id="{name}">')
            parts.extend(elems)
            parts.append("</g>")
        parts.append("</svg>")
        return "\n".join(parts) + "\n"


# ------------------------------------------------------------------ annotations
def draw_header(canvas: Canvas, title: str, subtitle: str = "", width=None, y=38):
    w = width or canvas.width
    canvas.rect("layer-background", 0, 0, canvas.width, canvas.height, fill="#ffffff", id="figure-bg")
    if title:
        canvas.text("layer-labels", w / 2, y, title, size=24, anchor="middle", weight="bold", id="figure-title")
    if subtitle:
        canvas.text("layer-labels", w / 2, y + 26, subtitle, size=14, anchor="middle", fill="#444444", id="figure-subtitle")


def draw_panels(canvas: Canvas, panels: list):
    for p in panels or []:
        rect = p.get("rect") or p.get("box")
        if not rect:
            continue
        x, y, w, h = rect
        canvas.rect("layer-panels", x, y, w, h, fill="#FAFAFA", stroke="#DDDDDD", sw=1, rx=8,
                    id=f"panel-{p.get('id', 'p')}")
        if p.get("label"):
            canvas.text("layer-labels", x + 14, y + 26, str(p["label"]), size=18, weight="bold",
                        id=f"panel-label-{p.get('id', 'p')}")
        if p.get("title"):
            canvas.text("layer-labels", x + w / 2, y + 26, str(p["title"]), size=15, anchor="middle", weight="bold")


# --------------------------------------------------------------------- diagram
def _node_rows(spec: dict):
    nodes = spec.get("nodes") or []
    ids = [n["id"] for n in nodes]
    rows = spec.get("rows")
    if rows:
        return [[i for i in r if i in ids] for r in rows]
    # topological layering (longest path from sources) by edges
    incoming = {i: 0 for i in ids}
    adj = {i: [] for i in ids}
    for e in spec.get("edges") or []:
        if e.get("source") in adj and e.get("target") in incoming:
            adj[e["source"]].append(e["target"])
            incoming[e["target"]] += 1
    layer = {i: 0 for i in ids}
    changed = True
    for _ in range(len(ids) + 2):
        changed = False
        for a, bs in adj.items():
            for b in bs:
                if layer[b] < layer[a] + 1:
                    layer[b] = layer[a] + 1
                    changed = True
        if not changed:
            break
    groups = {}
    for i in ids:
        groups.setdefault(layer[i], []).append(i)
    return [groups[k] for k in sorted(groups)]


def _clip_to_box(cx, cy, tx, ty, bw, bh):
    """Point where the line from box centre to (tx,ty) leaves the rectangle."""
    dx, dy = tx - cx, ty - cy
    if dx == 0 and dy == 0:
        return cx, cy
    sx = (bw / 2) / abs(dx) if dx else float("inf")
    sy = (bh / 2) / abs(dy) if dy else float("inf")
    s = min(sx, sy)
    return cx + dx * s, cy + dy * s


def draw_diagram(canvas: Canvas, diagram: dict, box=None):
    """Draw a flow/mechanism diagram inside box=(x,y,w,h). Nodes/edges carry data-source."""
    if not diagram:
        return {}
    nodes = diagram.get("nodes") or []
    if not nodes:
        return {}
    x0, y0, W, H = box or (60, 90, canvas.width - 120, 380)
    rows = _node_rows(diagram)
    pos = {}
    nr = max(1, len(rows))
    max_per_row = max(1, max(len(r) for r in rows))
    # node geometry
    node_boxes = {}
    if all("x" in n and "y" in n for n in nodes):
        for n in nodes:
            w = n.get("w", 180)
            h = n.get("h", 70)
            node_boxes[n["id"]] = (float(n["x"]) - w / 2, float(n["y"]) - h / 2, w, h)
    else:
        top = y0 + 44
        usable_h = H - 60
        row_h = usable_h / nr
        for ri, row in enumerate(rows):
            k = max(1, len(row))
            cell_w = (W - 40) / k
            for ci, nid in enumerate(row):
                w = min(200, cell_w * 0.78)
                h = min(74, row_h * 0.62)
                cx = x0 + 20 + cell_w * (ci + 0.5)
                cy = top + row_h * (ri + 0.5)
                node_boxes[nid] = (cx - w / 2, cy - h / 2, w, h)
    by_id = {n["id"]: n for n in nodes}
    for nid, (bx, by, bw, bh) in node_boxes.items():
        pos[nid] = (bx + bw / 2, by + bh / 2)
    # edges first (under nodes)
    for e in diagram.get("edges") or []:
        a, b = e.get("source"), e.get("target")
        if a not in node_boxes or b not in node_boxes:
            continue
        ax, ay = pos[a]
        bx, by = pos[b]
        aw, ah = node_boxes[a][2], node_boxes[a][3]
        bw, bh = node_boxes[b][2], node_boxes[b][3]
        x1, y1 = _clip_to_box(ax, ay, bx, by, aw, ah)
        x2, y2 = _clip_to_box(bx, by, ax, ay, bw, bh)
        style = (e.get("style") or "arrow").lower()
        color = {"activate": "#2F6E3B", "inhibit": "#B23A3A"}.get(style, "#555555")
        dash = "6 4" if style == "dashed" else None
        marker = "arrow-activate" if style == "activate" else ("arrow" if style != "inhibit" else None)
        if style == "inhibit":
            # line stops short of the target and ends with a T-bar
            dx, dy = x2 - x1, y2 - y1
            L = max(1e-6, math.hypot(dx, dy))
            ux, uy = dx / L, dy / L
            x2, y2 = x2 - ux * 10, y2 - uy * 10
            canvas.line("layer-diagram-edges", x1, y1, x2, y2, stroke=color, sw=1.8, dash=dash,
                        id=f"edge-{e.get('id', a + '-' + b)}", attrs={"data-source": e.get("source_key", ""),
                                                                    "data-edge-style": style})
            px, py = -uy, ux
            canvas.line("layer-diagram-edges", x2 - px * 9, y2 - py * 9, x2 + px * 9, y2 + py * 9,
                        stroke=color, sw=2.4, id=f"edge-bar-{e.get('id', a + '-' + b)}")
        else:
            canvas.line("layer-diagram-edges", x1, y1, x2, y2, stroke=color, sw=1.8, dash=dash,
                        marker_end=marker, id=f"edge-{e.get('id', a + '-' + b)}",
                        attrs={"data-source": e.get("source_key", ""), "data-edge-style": style})
        if e.get("label"):
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            canvas.text("layer-labels", mx, my - 5, str(e["label"]), size=11, anchor="middle",
                        fill=color, attrs={"data-source": e.get("source_key", "")})
    # nodes
    for nid, (bx, by, bw, bh) in node_boxes.items():
        n = by_id[nid]
        fill = n.get("fill") or "#EAF2FB"
        stroke = n.get("stroke") or "#4C78A8"
        canvas.rect("layer-diagram-nodes", bx, by, bw, bh, fill=fill, stroke=stroke, sw=1.6, rx=10,
                    id=f"node-{nid}", attrs={"data-source": n.get("source_key", ""), "data-entity": n.get("label", "")})
        label = str(n.get("label", nid))
        # wrap long labels to two lines
        max_chars = max(8, int(bw / (7.4)))
        if len(label) > max_chars and " " in label:
            cut = label.rfind(" ", 0, max_chars + 1)
            if cut <= 0:
                cut = max_chars
            l1, l2 = label[:cut].strip(), label[cut + 1:].strip()
            canvas.text("layer-diagram-nodes", bx + bw / 2, by + bh / 2 - 3, l1, size=13, anchor="middle",
                        weight="bold", id=f"label-{nid}-1", attrs={"data-source": n.get("source_key", "")})
            canvas.text("layer-diagram-nodes", bx + bw / 2, by + bh / 2 + 15, l2, size=13, anchor="middle",
                        weight="bold", id=f"label-{nid}-2", attrs={"data-source": n.get("source_key", "")})
        else:
            canvas.text("layer-diagram-nodes", bx + bw / 2, by + bh / 2 + 5, label, size=13, anchor="middle",
                        weight="bold", id=f"label-{nid}", attrs={"data-source": n.get("source_key", "")})
        if n.get("note"):
            canvas.text("layer-diagram-nodes", bx + bw / 2, by + bh + 15, str(n["note"]), size=10,
                        anchor="middle", fill="#555555", id=f"note-{nid}")
    return {"node_boxes": node_boxes}


# ----------------------------------------------------------------------- chart
def draw_chart(canvas: Canvas, chart: dict, box=None):
    """Bar / line / dot chart. Every datum must carry {category, value, cell:{file,row,column,raw}}.

    Values are plotted exactly (y axis starts at 0 for non-negative bars); each mark gets
    data-value (raw) and data-source (file#row=..,column=..) attributes; real <text> labels.
    """
    series = chart.get("series") or []
    if not series:
        return {}
    x0, y0, W, H = box or chart.get("panel") or (60, 90, canvas.width - 120, 360)
    title = chart.get("title", "")
    unit = chart.get("unit", "")
    ctype = (chart.get("type") or "bar").lower()
    ml, mr, mt, mb = 78, 24, 42, 66
    px, py, pw, ph = x0 + ml, y0 + mt, max(10, W - ml - mr), max(10, H - mt - mb)
    # categories in spec order
    cats = []
    for s in series:
        for c in s.get("cells") or []:
            if c.get("category") not in cats:
                cats.append(c.get("category"))
    vals = [float(c["value"]) for s in series for c in (s.get("cells") or []) if c.get("value") not in (None, "")]
    if not vals:
        return {}
    vmin, vmax = min(vals), max(vals)
    lo = 0.0 if vmin >= 0 and ctype == "bar" else (vmin - (vmax - vmin) * 0.1 if vmin != vmax else vmin - 1)
    hi = vmax + (vmax - vmin) * 0.15 if vmax != vmin else vmax + 1
    if hi == lo:
        hi = lo + 1
    # panel frame + title
    canvas.rect("layer-chart-axes", x0, y0, W, H, fill="#FFFFFF", stroke="#DDDDDD", sw=1, rx=6,
                id=f"chart-frame-{chart.get('id', 'c')}")
    if title:
        canvas.text("layer-labels", x0 + W / 2, y0 + 24, title, size=15, anchor="middle", weight="bold",
                    id=f"chart-title-{chart.get('id', 'c')}", attrs={"data-source": chart.get("source_key", "")})
    ylab = chart.get("y_label") or (unit and f"{unit}") or ""
    if ylab:
        canvas.text("layer-labels", x0 + 8, y0 + 40, ylab, size=11, fill="#444444", id=f"chart-ylabel-{chart.get('id', 'c')}")

    def Y(v):
        return py + ph - (float(v) - lo) / (hi - lo) * ph

    # grid + y ticks
    ticks = 5
    for i in range(ticks + 1):
        v = lo + (hi - lo) * i / ticks
        yy = Y(v)
        canvas.line("layer-chart-axes", px, yy, px + pw, yy, stroke="#E8E8E8", sw=1,
                    id=f"grid-{chart.get('id', 'c')}-{i}")
        canvas.text("layer-chart-axes", px - 8, yy + 4, fmt_num(v), size=10, anchor="end", fill="#555555",
                    id=f"ytick-{chart.get('id', 'c')}-{i}")
    canvas.line("layer-chart-axes", px, py, px, py + ph, stroke="#333333", sw=1.2, id=f"yaxis-{chart.get('id', 'c')}")
    canvas.line("layer-chart-axes", px, py + ph, px + pw, py + ph, stroke="#333333", sw=1.2, id=f"xaxis-{chart.get('id', 'c')}")
    ncat = max(1, len(cats))
    nser = max(1, len(series))
    slot = pw / ncat
    if ctype == "bar":
        bar_w = min(64, slot * 0.72 / nser)
        for si, s in enumerate(series):
            color = s.get("color") or PALETTE[si % len(PALETTE)]
            for ci, c in enumerate(s.get("cells") or []):
                cat = c.get("category")
                if cat not in cats:
                    continue
                k = cats.index(cat)
                cx = px + slot * (k + 0.5) - (nser * bar_w) / 2 + si * bar_w + bar_w / 2
                v = float(c["value"])
                yy = Y(max(v, lo if ctype == "bar" and vmin >= 0 else v))
                top = Y(v)
                left = cx - bar_w * 0.44
                bh = max(1.0, Y(lo) - top)
                cell = c.get("cell") or {}
                src = f"{cell.get('file', '')}#row={cell.get('row', '')},column={cell.get('value_column') or cell.get('column', '')}"
                canvas.rect("layer-chart-data", left, top, bar_w * 0.88, bh, fill=color, stroke="none",
                            id=f"bar-{chart.get('id', 'c')}-{si}-{k}",
                            attrs={"data-value": str(cell.get("raw", c["value"])), "data-numeric": str(v),
                                   "data-category": cat, "data-series": s.get("name", f"s{si}"),
                                   "data-source": src})
                if chart.get("show_values", True):
                    canvas.text("layer-labels", cx, top - 5, fmt_num(c.get("label", c["value"])), size=10,
                                anchor="middle", fill="#222222", id=f"val-{chart.get('id', 'c')}-{si}-{k}")
    else:
        for si, s in enumerate(series):
            color = s.get("color") or PALETTE[si % len(PALETTE)]
            pts = []
            for ci, c in enumerate(s.get("cells") or []):
                cat = c.get("category")
                if cat not in cats:
                    continue
                k = cats.index(cat)
                cx = px + slot * (k + 0.5)
                cy = Y(float(c["value"]))
                pts.append((cx, cy))
                cell = c.get("cell") or {}
                src = f"{cell.get('file', '')}#row={cell.get('row', '')},column={cell.get('value_column') or cell.get('column', '')}"
                canvas.circle("layer-chart-data", cx, cy, 5 if ctype == "line" else 6, fill=color, stroke="#ffffff", sw=1.5,
                              id=f"pt-{chart.get('id', 'c')}-{si}-{k}",
                              attrs={"data-value": str(cell.get("raw", c["value"])), "data-numeric": str(c["value"]),
                                     "data-category": cat, "data-series": s.get("name", f"s{si}"),
                                     "data-source": src})
                if chart.get("show_values", True):
                    canvas.text("layer-labels", cx, cy - 10, fmt_num(c.get("label", c["value"])), size=10,
                                anchor="middle", fill="#222222", id=f"val-{chart.get('id', 'c')}-{si}-{k}")
            if ctype == "line" and len(pts) > 1:
                canvas.polyline("layer-chart-data", pts, stroke=color, sw=2.2,
                                attrs={"data-series": s.get("name", f"s{si}")},
                                id=f"line-{chart.get('id', 'c')}-{si}")
    # x labels
    for k, cat in enumerate(cats):
        cx = px + slot * (k + 0.5)
        canvas.text("layer-chart-axes", cx, py + ph + 20, str(cat), size=11, anchor="middle",
                    id=f"xlabel-{chart.get('id', 'c')}-{k}", attrs={"data-source": chart.get("source_key", "")})
    if chart.get("x_label"):
        canvas.text("layer-labels", px + pw / 2, py + ph + 40, str(chart["x_label"]), size=11, anchor="middle",
                    fill="#444444", id=f"chart-xlabel-{chart.get('id', 'c')}")
    if chart.get("n_note"):
        canvas.text("layer-labels", px + pw, py + ph + 58, str(chart["n_note"]), size=10, anchor="end",
                    fill="#555555", id=f"chart-note-{chart.get('id', 'c')}")
    # legend
    if chart.get("legend", True) and len(series) > 1:
        lx = px + 8
        ly = py + 8
        for si, s in enumerate(series):
            color = s.get("color") or PALETTE[si % len(PALETTE)]
            canvas.rect("layer-legend", lx + si * 120, ly, 12, 12, fill=color, id=f"legend-box-{chart.get('id', 'c')}-{si}")
            canvas.text("layer-legend", lx + si * 120 + 16, ly + 11, str(s.get("name", f"s{si}")), size=10,
                        id=f"legend-text-{chart.get('id', 'c')}-{si}")
    return {"categories": cats, "values": vals}


def draw_legend(canvas: Canvas, items: list, x, y):
    cx = x
    for it in items or []:
        color = it.get("color") or "#333333"
        label = it.get("label") or it.get("name") or ""
        canvas.rect("layer-legend", cx, y, 14, 14, fill=color, id=f"key-box-{len(canvas.ids)}")
        canvas.text("layer-legend", cx + 20, y + 12, label, size=11, id=f"key-text-{len(canvas.ids)}")
        cx += 34 + max(60, len(label) * 7.2)


def draw_sources(canvas: Canvas, lines: list, y=None):
    y = y if y is not None else canvas.height - 16 - 16 * max(0, len(lines) - 1)
    for i, ln in enumerate(lines):
        canvas.text("layer-sources", 24, y + i * 15, str(ln), size=10, fill="#555555",
                    id=f"source-note-{i + 1}")


def png_to_pdf(png_path, pdf_path, resolution=200.0):
    """Embed the PNG preview into a real PDF (uses Pillow, which is also needed to rasterise)."""
    from PIL import Image  # type: ignore
    im = Image.open(png_path)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    pdf_path = str(pdf_path)
    im.save(pdf_path, "PDF", resolution=resolution)
    return {"ok": True, "pdf": pdf_path, "size": list(im.size), "resolution": resolution}


def png_size(png_path):
    """Read (width, height) from the PNG IHDR chunk without Pillow."""
    data = open(png_path, "rb").read(33)
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    import struct
    w, h = struct.unpack(">II", data[16:24])
    return int(w), int(h)
