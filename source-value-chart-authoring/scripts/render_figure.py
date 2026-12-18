#!/usr/bin/env python3
"""Render a chart specification to editable SVG + PNG + PDF.

Spec: work/chartspec.json (see templates/chartspec.template.json). Every data mark
carries data-source="file#sheet!col+row" and data-value="..." in the SVG so any bar,
point or cell can be traced back to the source cell.

Usage: python3 render_figure.py --spec work/chartspec.json --out /app/output [--work /app/work]
Writes: <figure_id>.svg/.png/.pdf, render_manifest.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import fmt, read_json, write_json  # noqa: E402
from figlib import Canvas, DEFAULT_PALETTE, blend, find_font, hex_to_rgb, text_width  # noqa: E402

CHART_TYPES = {"bar", "grouped_bar", "stacked_bar", "line", "scatter", "heatmap", "box"}


def num(v, default=None):
    try:
        if v is None or v == "":
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


def nice_ticks(lo, hi, n=5):
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return [0.0, 1.0]
    if hi == lo:
        hi = lo + (abs(lo) if lo else 1.0)
    span = hi - lo
    raw = span / max(1, n)
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if span / step <= n + 1:
            break
    start = math.floor(lo / step) * step
    end = math.ceil(hi / step) * step
    ticks = []
    t = start
    while t <= end + step * 0.5 + 1e-12:
        ticks.append(round(t, 10))
        t += step
    return ticks


def tick_label(v):
    if v == 0:
        return "0"
    av = abs(v)
    if av >= 10000 or av < 0.001:
        return f"{v:.2g}"
    return f"{v:.6g}"


def disp(v, sig=3):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    return fmt(float(v), sig)


def wrap(text, width_chars):
    words = str(text).split()
    if not words:
        return [str(text)]
    lines, cur = [], ""
    for w in words:
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= width_chars:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def source_tag(pt, extra=""):
    s = pt.get("source") or {}
    loc = s.get("file", "")
    if s.get("sheet"):
        loc += "#" + str(s["sheet"])
    if s.get("flatten") or s.get("path"):
        loc += "#" + str(s.get("flatten") or s.get("path"))
    if s.get("col") is not None:
        loc += "!" + str(s["col"])
    if s.get("row") is not None:
        loc += "+r" + str(s["row"])
    val = pt.get("y", pt.get("value"))
    if s.get("value") is not None:
        val = s.get("value")
    return {"source": loc or "derived", "source_value": disp(val, 6), "value": disp(pt.get("y", pt.get("value")), 6)}


class FigureRenderer:
    def __init__(self, spec):
        self.spec = spec
        self.style = spec.get("style") or {}
        self.palette = self.style.get("palette") or DEFAULT_PALETTE
        self.fs = float(self.style.get("font_size") or 11.0)
        self.sig = int(self.style.get("sig_figs") or 3)
        self.mm_to_px = 96.0 / 25.4
        self.W = float(spec.get("width_mm") or 170) * self.mm_to_px
        self.H = float(spec.get("height_mm") or 110) * self.mm_to_px
        self.cv = Canvas(self.W, self.H, background=self.style.get("background") or "#FFFFFF")
        self.marks = 0
        self.warnings = []

    def color(self, i, series=None):
        if series and series.get("color"):
            return series["color"]
        return self.palette[i % len(self.palette)]

    # ---------------------------------------------------------------- header
    def draw_header(self, pad):
        y = pad * 0.55
        title = self.spec.get("title", "")
        if title:
            for line in wrap(title, 95):
                self.cv.text(pad, y + 12, line, size=15.5, weight="bold", fill="#111111", role="title")
                y += 19
        sub = self.spec.get("subtitle", "")
        if sub:
            for line in wrap(sub, 130):
                self.cv.text(pad, y + 10, line, size=10.5, fill="#444444", role="subtitle")
                y += 14
        return y + 8

    # ---------------------------------------------------------------- legend
    def draw_legend(self, x, y, items, size=None, max_w=1000):
        """items: [(label, color)]. Returns height consumed."""
        size = size or self.fs - 0.5
        cx, cy = x, y
        row_h = size + 7
        for label, col in items:
            w = 18 + text_width(label, size) + 18
            if cx + w > x + max_w and cx > x:
                cx = x
                cy += row_h
            self.cv.rect(cx, cy - size * 0.72, 11, 11, fill=col, stroke="#333333", sw=0.5, role="legend-swatch")
            self.cv.text(cx + 16, cy, str(label), size=size, fill="#222222", role="legend-label")
            cx += w
        return cy + row_h - y + 1

    # ---------------------------------------------------------------- scales
    def _xy(self, panel):
        pts = []
        for s in panel.get("series", []):
            for p in s.get("points", []):
                if p.get("y") is not None or p.get("value") is not None:
                    pts.append(p)
        xs_raw = []
        xvals = (panel.get("x") or {}).get("values")
        if xvals:
            xs_raw = list(xvals)
        else:
            seen = []
            for p in pts:
                if p.get("x") is not None and p["x"] not in seen:
                    seen.append(p["x"])
            xs_raw = seen
        x_numeric = all(num(x) is not None for x in xs_raw) and bool(xs_raw) and not (panel.get("x") or {}).get("type") == "category"
        yvals = []
        for p in pts:
            v = p.get("y", p.get("value"))
            if v is not None:
                yvals.append(float(v))
            if p.get("err") is not None:
                e = p["err"]
                if isinstance(e, (list, tuple)):
                    yvals += [float(v) - float(e[0]), float(v) + float(e[1])] if v is not None else []
                else:
                    yvals += [float(v) - float(e), float(v) + float(e)]
        if not yvals:
            yvals = [0.0, 1.0]
        lo, hi = min(yvals), max(yvals)
        for a in panel.get("annotations", []) or []:
            if a.get("y") is not None:
                lo, hi = min(lo, float(a["y"])), max(hi, float(a["y"]))
        ycfg = panel.get("y") or {}
        chart = panel.get("chart", "bar")
        if ycfg.get("min") is not None:
            lo = float(ycfg["min"])
        elif chart in ("bar", "grouped_bar", "stacked_bar") and lo >= 0:
            lo = 0.0
        else:
            pad = (hi - lo) * 0.08 or (abs(hi) * 0.08 or 1.0)
            lo = lo - pad
        if ycfg.get("max") is not None:
            hi = float(ycfg["max"])
        else:
            pad = (hi - lo) * 0.06 or (abs(hi) * 0.06 or 1.0)
            hi = hi + pad
        if chart in ("bar", "grouped_bar", "stacked_bar"):
            hi = max(hi, max(yvals) * 1.12 if hi > 0 else hi)
            if ycfg.get("min") is None:
                lo = min(0.0, lo)
        yticks = nice_ticks(lo, hi, 5)
        lo, hi = min(lo, yticks[0]), max(hi, yticks[-1])
        return {"pts": pts, "xs": xs_raw, "x_numeric": x_numeric, "ylo": lo, "yhi": hi, "yticks": yticks, "chart": chart}

    def _ypos(self, v, top, h, lo, hi):
        if hi == lo:
            return top + h / 2
        return top + h * (1 - (float(v) - lo) / (hi - lo))

    def _xpos(self, x, panel, xs, x_numeric, left, w, ncat):
        if x_numeric:
            xmin, xmax = min(xs), max(xs)
            if xmax == xmin:
                return left + w / 2
            return left + w * (float(x) - xmin) / (xmax - xmin)
        try:
            i = [str(v) for v in xs].index(str(x))
        except ValueError:
            i = 0
        return left + (i + 0.5) * w / max(1, ncat)

    # ---------------------------------------------------------------- axes
    def draw_axes(self, panel, box, sc, show_xlabel=True):
        left, top, w, h = box
        cv = self.cv
        ycfg = panel.get("y") or {}
        xcfg = panel.get("x") or {}
        ylabel = (str(ycfg.get("label", "")) + (f" ({ycfg['unit']})" if ycfg.get("unit") else "")).strip()
        if ylabel:
            cv.text(left, top - 7, ylabel, size=self.fs, fill="#222222", anchor="start", role="axis-label-y")
        xlabel = (str(xcfg.get("label", "")) + (f" ({xcfg['unit']})" if xcfg.get("unit") else "")).strip()
        if xlabel and show_xlabel:
            cv.text(left + w / 2, top + h + (30 if not sc["x_numeric"] else 34), xlabel, size=self.fs,
                    fill="#222222", anchor="middle", role="axis-label-x")
        # y grid + ticks
        for t in sc["yticks"]:
            yy = self._ypos(t, top, h, sc["ylo"], sc["yhi"])
            if (self.style.get("grid", True)) and t != sc["yticks"][0]:
                cv.line(left, yy, left + w, yy, stroke="#E3E6EA", sw=0.8, role="grid")
            cv.line(left - 4, yy, left, yy, stroke="#333333", sw=1.0, role="tick")
            cv.text(left - 8, yy + 3.6, tick_label(t), size=self.fs - 1.5, fill="#333333", anchor="end", role="tick-label")
        cv.line(left, top, left, top + h, stroke="#333333", sw=1.0, role="axis")
        cv.line(left, top + h, left + w, top + h, stroke="#333333", sw=1.0, role="axis")
        xs = sc["xs"]
        ncat = len(xs) if xs else 1
        if sc["x_numeric"]:
            xmin, xmax = min(xs), max(xs)
            for t in nice_ticks(xmin, xmax, 6):
                if t < xmin - 1e-9 or t > xmax + 1e-9:
                    continue
                xx = self._xpos(t, panel, xs, True, left, w, ncat)
                cv.line(xx, top + h, xx, top + h + 4, stroke="#333333", sw=1.0, role="tick")
                cv.text(xx, top + h + 17, tick_label(t), size=self.fs - 1.5, fill="#333333", anchor="middle", role="tick-label")
        else:
            # categorical labels: shrink font / rotate-free wrapping
            max_chars = 12
            size = self.fs - 1.5
            if ncat > 10:
                size = max(7.0, self.fs - 3.0)
            if ncat > 18:
                max_chars = 9
            for i, xv in enumerate(xs):
                xx = left + (i + 0.5) * w / ncat
                lines = wrap(str(xv), max_chars) if len(str(xv)) > max_chars else [str(xv)]
                if len(lines) > 2:
                    lines = lines[:2]
                    lines[1] = lines[1][: max_chars - 1] + "…"
                for li, line in enumerate(lines):
                    cv.text(xx, top + h + 14 + li * 11, line, size=size, fill="#333333", anchor="middle", role="tick-label", data={"raw": xv})

    # ---------------------------------------------------------------- charts
    def draw_panel(self, panel, box, label=""):
        chart = panel.get("chart", "bar")
        cv = self.cv
        left, top, w, h = box
        if label:
            cv.text(left - 44, top - 22, label, size=13, weight="bold", fill="#111111", role="panel-label")
        if panel.get("title"):
            cv.text(left, top - 24, str(panel["title"]), size=self.fs + 1.0, weight="bold", fill="#111111", role="panel-title")
        sc = self._xy(panel)
        series = panel.get("series", [])
        legend_items = []
        if chart == "heatmap":
            return self.draw_heatmap(panel, box, sc)
        if chart == "box":
            return self.draw_box(panel, box, sc)
        if len(series) > 1 or panel.get("legend"):
            for i, s in enumerate(series):
                if s.get("legend", True):
                    legend_items.append((s.get("name", f"series {i+1}"), self.color(i, s)))
            if legend_items:
                lh = self.draw_legend(left + 4, top - 8, legend_items, size=self.fs - 1.0, max_w=w)
                top = top + lh + 2
                h = h - lh
                box = (left, top, w, h)
                sc = self._xy(panel)
        self.draw_axes(panel, box, sc)
        if chart in ("bar", "grouped_bar", "stacked_bar"):
            self.draw_bars(panel, box, sc, chart, series)
        elif chart in ("line", "scatter"):
            self.draw_xy(panel, box, sc, chart, series)
        else:
            self.warnings.append(f"unknown chart type {chart!r} — drawn as bar")
            self.draw_bars(panel, box, sc, "bar", series)
        self.draw_annotations(panel, box, sc)
        return box

    def draw_bars(self, panel, box, sc, chart, series):
        left, top, w, h = box
        cv = self.cv
        xs = sc["xs"]
        n = len(xs)
        if n == 0:
            return
        band = w / n
        ns = max(1, len(series))
        if chart == "stacked_bar":
            totals = {}
            for i, s in enumerate(series):
                col = self.color(i, s)
                for p in s.get("points", []):
                    yv = num(p.get("y", p.get("value")), None)
                    if yv is None:
                        continue
                    xp = p.get("x", xs[0])
                    idx = 0 if sc["x_numeric"] else ([str(v) for v in xs].index(str(xp)) if str(xp) in [str(v) for v in xs] else 0)
                    base = totals.get(idx, 0.0)
                    y0 = self._ypos(base, top, h, sc["ylo"], sc["yhi"])
                    y1 = self._ypos(base + yv, top, h, sc["ylo"], sc["yhi"])
                    x0 = left + idx * band + band * 0.18
                    cv.rect(x0, min(y0, y1), band * 0.64, abs(y1 - y0), fill=col, stroke="#FFFFFF", sw=0.5,
                            data=source_tag(p), role="data-bar")
                    self.marks += 1
                    if p.get("err") is not None:
                        e = num(p["err"], 0) or 0
                        ye = self._ypos(base + yv + e, top, h, sc["ylo"], sc["yhi"])
                        cv.line(x0 + band * 0.32, y1, x0 + band * 0.32, ye, stroke="#222222", sw=1.0, role="error-bar")
                    totals[idx] = base + yv
            return
        group_w = band * 0.78
        bw = group_w / ns
        for i, s in enumerate(series):
            col = self.color(i, s)
            for p in s.get("points", []):
                yv = num(p.get("y", p.get("value")), None)
                if yv is None:
                    continue
                xp = p.get("x", xs[0] if xs else None)
                if sc["x_numeric"]:
                    idx = 0
                    xx = self._xpos(xp, panel, xs, True, left, w, n)
                    x0 = xx - group_w / 2 + i * bw
                else:
                    idx = [str(v) for v in xs].index(str(xp)) if str(xp) in [str(v) for v in xs] else 0
                    x0 = left + idx * band + (band - group_w) / 2 + i * bw
                base_y = self._ypos(max(sc["ylo"], 0.0) if chart != "bar" else sc["ylo"], top, h, sc["ylo"], sc["yhi"]) if chart == "bar" else self._ypos(0.0 if sc["ylo"] <= 0 <= sc["yhi"] else sc["ylo"], top, h, sc["ylo"], sc["yhi"])
                y_top = self._ypos(yv, top, h, sc["ylo"], sc["yhi"])
                cv.rect(x0 + bw * 0.08, min(y_top, base_y), max(1.0, bw * 0.84), abs(base_y - y_top), fill=col,
                        stroke="#FFFFFF", sw=0.6, data=source_tag(p), role="data-bar")
                self.marks += 1
                if p.get("err") is not None:
                    e = p["err"]
                    if isinstance(e, (list, tuple)):
                        elo, ehi = num(e[0], 0) or 0, num(e[1], 0) or 0
                    else:
                        elo = ehi = num(e, 0) or 0
                    cx = x0 + bw * 0.5
                    ylo = self._ypos(yv - elo, top, h, sc["ylo"], sc["yhi"])
                    yhi = self._ypos(yv + ehi, top, h, sc["ylo"], sc["yhi"])
                    cv.line(cx, ylo, cx, yhi, stroke="#222222", sw=1.0, role="error-bar", data=source_tag(p))
                    cv.line(cx - 4, ylo, cx + 4, ylo, stroke="#222222", sw=1.0, role="error-bar")
                    cv.line(cx - 4, yhi, cx + 4, yhi, stroke="#222222", sw=1.0, role="error-bar")
                if self.style.get("show_values"):
                    txt = disp(num(p.get("y", p.get("value")), None), self.sig)
                    cv.text(x0 + bw * 0.5, min(y_top, base_y) - 4, txt, size=self.fs - 2.0, fill="#222222", anchor="middle", role="value-label")

    def draw_xy(self, panel, box, sc, chart, series):
        left, top, w, h = box
        cv = self.cv
        xs = sc["xs"]
        for i, s in enumerate(series):
            col = self.color(i, s)
            pts = []
            for p in sorted(s.get("points", []), key=lambda d: (num(d.get("x"), 0) if sc["x_numeric"] else 0)):
                yv = num(p.get("y", p.get("value")), None)
                if yv is None:
                    continue
                x = num(p.get("x"), p.get("x")) if sc["x_numeric"] else p.get("x")
                xx = self._xpos(x, panel, xs, sc["x_numeric"], left, w, len(xs) or 1)
                yy = self._ypos(yv, top, h, sc["ylo"], sc["yhi"])
                pts.append((xx, yy, p, yv))
            if chart == "line" and len(pts) >= 2:
                cv.polyline([(x, y) for x, y, _p, _v in pts], stroke=col, sw=2.0, role="data-line",
                            data={"series": s.get("name", "")})
            for xx, yy, p, yv in pts:
                if p.get("err") is not None:
                    e = p["err"]
                    elo, ehi = (num(e[0], 0) or 0, num(e[1], 0) or 0) if isinstance(e, (list, tuple)) else ((num(e, 0) or 0), (num(e, 0) or 0))
                    ylo = self._ypos(yv - elo, top, h, sc["ylo"], sc["yhi"])
                    yhi = self._ypos(yv + ehi, top, h, sc["ylo"], sc["yhi"])
                    cv.line(xx, ylo, xx, yhi, stroke="#333333", sw=1.0, role="error-bar", data=source_tag(p))
                    cv.line(xx - 3.5, ylo, xx + 3.5, ylo, stroke="#333333", sw=1.0, role="error-bar")
                    cv.line(xx - 3.5, yhi, xx + 3.5, yhi, stroke="#333333", sw=1.0, role="error-bar")
                cv.circle(xx, yy, 4.0 if chart == "scatter" else 3.2, fill=col, stroke="#FFFFFF", sw=0.8,
                          data=source_tag(p), role="data-point")
                self.marks += 1

    def draw_annotations(self, panel, box, sc):
        left, top, w, h = box
        cv = self.cv
        for a in panel.get("annotations", []) or []:
            yv = num(a.get("y"), None)
            if yv is None:
                continue
            yy = self._ypos(yv, top, h, sc["ylo"], sc["yhi"])
            if a.get("x1") is not None and a.get("x2") is not None:
                x1 = self._xpos(a["x1"], panel, sc["xs"], sc["x_numeric"], left, w, len(sc["xs"]) or 1)
                x2 = self._xpos(a["x2"], panel, sc["xs"], sc["x_numeric"], left, w, len(sc["xs"]) or 1)
                cv.line(x1, yy, x2, yy, stroke="#222222", sw=1.1, role="annotation")
                cv.line(x1, yy, x1, yy + 5, stroke="#222222", sw=1.1, role="annotation")
                cv.line(x2, yy, x2, yy + 5, stroke="#222222", sw=1.1, role="annotation")
                if a.get("text"):
                    cv.text((x1 + x2) / 2, yy - 4, a["text"], size=self.fs - 1.5, fill="#222222", anchor="middle", role="annotation")
            elif a.get("x") is not None:
                x1 = self._xpos(a["x"], panel, sc["xs"], sc["x_numeric"], left, w, len(sc["xs"]) or 1)
                cv.text(x1, yy, a.get("text", ""), size=self.fs - 1.5, fill="#222222", anchor=a.get("anchor", "middle"), role="annotation")

    def draw_heatmap(self, panel, box, sc):
        left, top, w, h = box
        cv = self.cv
        xcfg, ycfg = panel.get("x") or {}, panel.get("y") or {}
        cols = xcfg.get("values") or []
        rows = ycfg.get("values") or []
        cells = []
        for s in panel.get("series", []):
            cells += s.get("points", [])
        if not cols:
            cols = []
            for c in cells:
                if c.get("x") not in cols:
                    cols.append(c.get("x"))
        if not rows:
            rows = []
            for c in cells:
                r = c.get("row", c.get("y_label"))
                if r not in rows:
                    rows.append(r)
        vals = [num(c.get("value", c.get("y")), None) for c in cells]
        vals = [v for v in vals if v is not None]
        if not vals:
            vals = [0.0, 1.0]
        vmin, vmax = min(vals), max(vals)
        if vmin == vmax:
            vmax = vmin + 1
        palette = panel.get("color_scale") or ["#F7FBFF", "#C6DBEF", "#6BAED6", "#2171B5", "#08306B"]
        label = (str(xcfg.get("label", "")) + (f" ({xcfg['unit']})" if xcfg.get("unit") else "")).strip()
        ylabel = (str(ycfg.get("label", "")) + (f" ({ycfg['unit']})" if ycfg.get("unit") else "")).strip()
        if ylabel:
            cv.text(left, top - 7, ylabel, size=self.fs, fill="#222222", role="axis-label-y")
        if label:
            cv.text(left + w / 2, top + h + 34, label, size=self.fs, fill="#222222", anchor="middle", role="axis-label-x")
        ncol, nrow = max(1, len(cols)), max(1, len(rows))
        cw, ch = w / ncol, h / nrow
        for c in cells:
            xv = c.get("x")
            rv = c.get("row", c.get("y_label"))
            try:
                ci = [str(v) for v in cols].index(str(xv))
            except ValueError:
                continue
            try:
                ri = [str(v) for v in rows].index(str(rv))
            except ValueError:
                continue
            v = num(c.get("value", c.get("y")), None)
            if v is None:
                continue
            t = (v - vmin) / (vmax - vmin)
            col = palette[0]
            if t > 0:
                seg = min(len(palette) - 2, int(t * (len(palette) - 1)))
                local = t * (len(palette) - 1) - seg
                col = blend(palette[seg], palette[seg + 1], local)
            x0 = left + ci * cw
            y0 = top + ri * ch
            cv.rect(x0, y0, cw, ch, fill=col, stroke="#FFFFFF", sw=0.8, data=source_tag(c), role="data-cell")
            self.marks += 1
            if self.style.get("show_values", True) and ncol * nrow <= 100 and cw > 26 and ch > 14:
                txtc = "#FFFFFF" if t > 0.55 else "#111111"
                cv.text(x0 + cw / 2, y0 + ch / 2 + 3.5, disp(v, self.sig), size=max(7.0, self.fs - 2.5), fill=txtc,
                        anchor="middle", role="value-label")
        for i, xv in enumerate(cols):
            cv.text(left + (i + 0.5) * cw, top + h + 14, str(xv), size=max(7.5, self.fs - 2), fill="#333333", anchor="middle", role="tick-label")
        for j, rv in enumerate(rows):
            cv.text(left - 6, top + (j + 0.5) * ch + 3.5, str(rv), size=max(7.5, self.fs - 2), fill="#333333", anchor="end", role="tick-label")
        # colorbar
        cbx = left + w + 14
        cbw = 12
        steps = 40
        for k in range(steps):
            t = k / (steps - 1)
            seg = min(len(palette) - 2, int(t * (len(palette) - 1)))
            local = t * (len(palette) - 1) - seg
            col = blend(palette[seg], palette[seg + 1], local)
            yy = top + h - (k + 1) * h / steps
            cv.rect(cbx, yy, cbw, h / steps + 0.6, fill=col, stroke="none", role="colorbar")
        cv.rect(cbx, top, cbw, h, fill="none", stroke="#333333", sw=0.8, role="colorbar")
        for t in (vmin, (vmin + vmax) / 2, vmax):
            yy = top + h * (1 - (t - vmin) / (vmax - vmin))
            cv.text(cbx + cbw + 5, yy + 3, disp(t, self.sig), size=self.fs - 2, fill="#333333", role="colorbar-tick")
        if panel.get("title"):
            cv.text(left, top - 24, str(panel["title"]), size=self.fs + 1.0, weight="bold", fill="#111111", role="panel-title")

    def draw_box(self, panel, box, sc):
        left, top, w, h = box
        cv = self.cv
        series = panel.get("series", [])
        xs = [s.get("name", f"G{i+1}") for i, s in enumerate(series)]
        n = max(1, len(series))
        band = w / n
        cv.text(left, top - 7, str((panel.get("y") or {}).get("label", "")), size=self.fs, fill="#222222", role="axis-label-y")
        for t in sc["yticks"]:
            yy = self._ypos(t, top, h, sc["ylo"], sc["yhi"])
            if self.style.get("grid", True) and t != sc["yticks"][0]:
                cv.line(left, yy, left + w, yy, stroke="#E3E6EA", sw=0.8, role="grid")
            cv.text(left - 8, yy + 3.6, tick_label(t), size=self.fs - 1.5, fill="#333333", anchor="end", role="tick-label")
        cv.line(left, top, left, top + h, stroke="#333333", sw=1.0, role="axis")
        cv.line(left, top + h, left + w, top + h, stroke="#333333", sw=1.0, role="axis")
        for i, s in enumerate(series):
            vals = [num(p.get("y", p.get("value")), None) for p in s.get("points", [])]
            vals = sorted(v for v in vals if v is not None)
            if not vals:
                continue
            med = _quantile(vals, 0.5)
            q1, q3 = _quantile(vals, 0.25), _quantile(vals, 0.75)
            iqr = q3 - q1
            lo_w = min([v for v in vals if v >= q1 - 1.5 * iqr] or [vals[0]])
            hi_w = max([v for v in vals if v <= q3 + 1.5 * iqr] or [vals[-1]])
            outl = [v for v in vals if v < lo_w or v > hi_w]
            col = self.color(i, s)
            cx = left + (i + 0.5) * band
            bw = band * 0.42
            def yp(v):
                return self._ypos(v, top, h, sc["ylo"], sc["yhi"])
            cv.line(cx, yp(hi_w), cx, yp(q3), stroke="#333333", sw=1.1, role="box-whisker")
            cv.line(cx, yp(q1), cx, yp(lo_w), stroke="#333333", sw=1.1, role="box-whisker")
            cv.line(cx - bw * 0.35, yp(hi_w), cx + bw * 0.35, yp(hi_w), stroke="#333333", sw=1.1, role="box-whisker")
            cv.line(cx - bw * 0.35, yp(lo_w), cx + bw * 0.35, yp(lo_w), stroke="#333333", sw=1.1, role="box-whisker")
            cv.rect(cx - bw / 2, yp(q3), bw, max(1.0, yp(q1) - yp(q3)), fill=col, stroke="#222222", sw=1.2,
                    data={"source": _box_source(s), "n": len(vals), "role": "data-box"}, role="data-box")
            self.marks += 1
            cv.line(cx - bw / 2, yp(med), cx + bw / 2, yp(med), stroke="#222222", sw=1.8, role="box-median")
            for ov in outl:
                cv.circle(cx, yp(ov), 3.0, fill="#FFFFFF", stroke="#222222", sw=1.0, role="outlier")
            cv.text(cx, top + h + 14, str(xs[i]), size=self.fs - 1.5, fill="#333333", anchor="middle", role="tick-label", data={"raw": xs[i]})
        xcfg = panel.get("x") or {}
        if xcfg.get("label"):
            cv.text(left + w / 2, top + h + 32, str(xcfg["label"]), size=self.fs, fill="#222222", anchor="middle", role="axis-label-x")

    # ---------------------------------------------------------------- footer
    def draw_footer(self, y, pad):
        cv = self.cv
        notes = []
        if self.spec.get("source_note"):
            notes.append(str(self.spec["source_note"]))
        if self.spec.get("caption"):
            notes.append(str(self.spec["caption"]))
        for n in notes:
            for line in wrap(n, 140):
                cv.text(pad, y, line, size=max(8.0, self.fs - 2.5), fill="#555555", role="caption")
                y += 12
        return y

    # ---------------------------------------------------------------- run
    def render(self):
        spec = self.spec
        pad = 26.0
        y0 = self.draw_header(pad)
        panels = spec.get("panels") or []
        if not panels:
            raise SystemExit("chartspec has no panels")
        cols = int((spec.get("layout") or {}).get("columns") or (1 if len(panels) == 1 else 2 if len(panels) <= 4 else 3))
        cols = max(1, min(cols, len(panels)))
        rows = int(math.ceil(len(panels) / cols))
        footer_h = 34 + (14 * (1 if spec.get("caption") else 0))
        bottom_pad = 20 + footer_h
        grid_top = max(y0, 58.0) if spec.get("title") else max(y0, 24.0)
        grid_h = max(80.0, self.H - grid_top - bottom_pad)
        gap_x, gap_y = 34.0, 30.0
        cell_w = (self.W - 2 * pad - (cols - 1) * gap_x) / cols
        cell_h = (grid_h - (rows - 1) * gap_y) / rows
        last_bottom = grid_top
        for idx, panel in enumerate(panels):
            r, c = divmod(idx, cols)
            px = pad + c * (cell_w + gap_x)
            py = grid_top + r * (cell_h + gap_y)
            # inner plot area
            plot_left = px + 52
            plot_right = px + cell_w - 10
            plot_top = py + 26
            plot_h = cell_h - 26 - 44
            if panel.get("chart") == "heatmap":
                plot_right = px + cell_w - 34
            box = (plot_left, plot_top, max(40.0, plot_right - plot_left), max(40.0, plot_h))
            label = panel.get("label") or (chr(65 + idx) if len(panels) > 1 else "")
            box2 = self.draw_panel(panel, box, label=label)
            last_bottom = max(last_bottom, py + cell_h)
        self.draw_footer(min(self.H - 14, last_bottom + 22), pad)
        return self.cv


def _quantile(sorted_xs, q):
    n = len(sorted_xs)
    if n == 0:
        return 0.0
    if n == 1:
        return sorted_xs[0]
    pos = (n - 1) * q
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    if lo == hi:
        return sorted_xs[lo]
    return sorted_xs[lo] + (sorted_xs[hi] - sorted_xs[lo]) * (pos - lo)


def _box_source(series):
    srcs = []
    for p in series.get("points", []):
        s = p.get("source") or {}
        srcs.append(f"{s.get('file','?')}#{s.get('sheet','')}!{s.get('col','')}+r{s.get('row','')}")
    return ";".join(srcs[:6])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default="")
    ap.add_argument("--no-png", action="store_true")
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args()
    spec = read_json(a.spec)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(a.work) if a.work else Path(a.spec).resolve().parent
    fig_id = str(spec.get("figure_id") or spec.get("figure") or "figure")
    fig_id = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in fig_id)

    r = FigureRenderer(spec)
    canvas = r.render()
    svg_path = out / f"{fig_id}.svg"
    svg_text = canvas.to_svg(title=spec.get("title", ""), desc=spec.get("caption", "") or spec.get("subtitle", ""))
    svg_path.write_text(svg_text, encoding="utf-8")

    dpi = int((spec.get("style") or {}).get("dpi") or 300)
    font_path = (spec.get("style") or {}).get("font_path") or find_font()
    manifest = {
        "figure_id": fig_id,
        "svg": svg_path.name,
        "svg_bytes": svg_path.stat().st_size,
        "svg_sha256": hashlib.sha256(svg_text.encode("utf-8")).hexdigest(),
        "svg_text_elements": svg_text.count("<text "),
        "svg_data_marks": r.marks,
        "width_mm": spec.get("width_mm"), "height_mm": spec.get("height_mm"),
        "canvas_units": [round(r.W, 2), round(r.H, 2)],
        "dpi": dpi,
        "font": font_path or "(PIL default)",
        "marks": r.marks,
        "warnings": r.warnings,
        "png": None, "pdf": None, "pdf_text_mode": None,
    }
    if not a.no_png:
        png_path = out / f"{fig_id}.png"
        ok, msg = canvas.to_png(str(png_path), dpi=dpi, font_path=font_path)
        manifest["png"] = png_path.name if ok else None
        manifest["png_note"] = msg if not ok else "ok"
        if ok:
            manifest["png_bytes"] = png_path.stat().st_size
            manifest["png_sha256"] = hashlib.sha256(png_path.read_bytes()).hexdigest()
            try:
                from PIL import Image
                with Image.open(png_path) as im:
                    manifest["png_size"] = list(im.size)
                    # non-blank check: share of non-white pixels
                    small = im.convert("L").resize((64, 48))
                    px = list(small.getdata())
                    manifest["png_nonwhite_ratio"] = round(sum(1 for v in px if v < 250) / max(1, len(px)), 4)
            except Exception as e:
                manifest["png_note"] = f"saved but inspection failed: {e}"
    if not a.no_pdf:
        pdf_path = out / f"{fig_id}.pdf"
        ok, mode, msg = canvas.to_pdf(str(pdf_path), meta_title=spec.get("title", ""), dpi=dpi, font_path=font_path)
        manifest["pdf"] = pdf_path.name if ok else None
        manifest["pdf_text_mode"] = mode if ok else None
        manifest["pdf_note"] = msg if not ok else "ok"
        if ok:
            manifest["pdf_bytes"] = pdf_path.stat().st_size
            manifest["pdf_sha256"] = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
            with open(pdf_path, "rb") as fh:
                manifest["pdf_header_ok"] = fh.read(5) == b"%PDF-"
    write_json(work / "render_manifest.json", manifest)
    print(f"RENDER figure={fig_id} marks={r.marks} svg={manifest['svg_bytes']}B png={manifest['png']} pdf={manifest['pdf']} pdf_mode={manifest['pdf_text_mode']} warnings={len(r.warnings)}")
    for w in r.warnings:
        print("  warning:", w)


if __name__ == "__main__":
    main()
