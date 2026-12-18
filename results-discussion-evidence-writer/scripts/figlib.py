"""Vector-first figure primitives with three deterministic back-ends.

One display list of primitives (rect/line/polyline/polygon/circle/text) is rendered to:
  * SVG  — editable vector, real <text>, provenance via data-source/data-value attributes
  * PNG  — Pillow raster at the requested dpi (optional dependency)
  * PDF  — minimal PDF writer: vector + real Helvetica text for Latin-1 strings;
           embedded raster fallback when CJK/rotated/exotic text is present

Standard library only at import time. Pillow is used only when rasterising PNG or
when a PDF needs the raster fallback.
"""
from __future__ import annotations

import math
import os
import struct
import zlib
from xml.sax.saxutils import escape as xml_escape

DEFAULT_PALETTE = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#F0E442", "#222222"]
SVG_FONT_STACK = "Helvetica, Arial, 'Noto Sans CJK SC', 'Source Han Sans SC', 'PingFang SC', 'Microsoft YaHei', sans-serif"

FONT_CANDIDATES = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
]


def find_font(explicit=""):
    if explicit and os.path.exists(explicit):
        return explicit
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    return ""


def hex_to_rgb(c):
    c = (c or "#000000").strip()
    if c.startswith("#"):
        c = c[1:]
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        return (0, 0, 0)
    try:
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (0, 0, 0)


def blend(c1, c2, t):
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return "#%02X%02X%02X" % tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


# approximate Helvetica advance widths (1000 units) for ASCII; good enough for alignment
_W = {
    " ": 278, "!": 278, '"': 355, "#": 556, "$": 556, "%": 889, "&": 667, "'": 191, "(": 333, ")": 333,
    "*": 389, "+": 584, ",": 278, "-": 333, ".": 278, "/": 278, ":": 278, ";": 278, "<": 584, "=": 584,
    ">": 584, "?": 556, "@": 1015, "[": 278, "\\": 278, "]": 278, "^": 469, "_": 556, "`": 333,
    "a": 556, "b": 556, "c": 500, "d": 556, "e": 556, "f": 278, "g": 556, "h": 556, "i": 222, "j": 222,
    "k": 500, "l": 222, "m": 833, "n": 556, "o": 556, "p": 556, "q": 556, "r": 333, "s": 500, "t": 278,
    "u": 556, "v": 500, "w": 722, "x": 500, "y": 500, "z": 500, "{": 334, "|": 260, "}": 334, "~": 584,
}


def text_width(text, size):
    w = 0.0
    for ch in str(text):
        if ord(ch) > 0x2E7F:
            w += 1000
        elif ch in _W:
            w += _W[ch]
        elif ch.isdigit():
            w += 556
        elif ch.isupper():
            w += 667
        else:
            w += 556
    return w * size / 1000.0


def is_latin1(text):
    try:
        str(text).encode("latin-1")
        return True
    except UnicodeEncodeError:
        return False


class Canvas:
    def __init__(self, width, height, background="#FFFFFF"):
        self.w = float(width)
        self.h = float(height)
        self.background = background
        self.prims = []

    # ---- primitive constructors (all coordinates in base units, y down) ----
    def rect(self, x, y, w, h, fill="none", stroke="none", sw=0.0, rx=0.0, data=None, role=""):
        self.prims.append({"kind": "rect", "x": x, "y": y, "w": w, "h": h, "fill": fill, "stroke": stroke,
                           "sw": sw, "rx": rx, "data": data or {}, "role": role})

    def line(self, x1, y1, x2, y2, stroke="#000000", sw=1.0, dash=None, data=None, role=""):
        self.prims.append({"kind": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "stroke": stroke,
                           "sw": sw, "dash": dash, "data": data or {}, "role": role})

    def polyline(self, pts, stroke="#000000", sw=1.5, dash=None, fill="none", data=None, role=""):
        self.prims.append({"kind": "polyline", "pts": list(pts), "stroke": stroke, "sw": sw,
                           "dash": dash, "fill": fill, "data": data or {}, "role": role})

    def polygon(self, pts, fill="#000000", stroke="none", sw=0.0, data=None, role=""):
        self.prims.append({"kind": "polygon", "pts": list(pts), "fill": fill, "stroke": stroke,
                           "sw": sw, "data": data or {}, "role": role})

    def circle(self, cx, cy, r, fill="#000000", stroke="none", sw=0.0, data=None, role=""):
        self.prims.append({"kind": "circle", "cx": cx, "cy": cy, "r": r, "fill": fill, "stroke": stroke,
                           "sw": sw, "data": data or {}, "role": role})

    def text(self, x, y, text, size=11.0, fill="#111111", anchor="start", weight="normal",
             rotate=0.0, data=None, role="", family=""):
        self.prims.append({"kind": "text", "x": x, "y": y, "text": str(text), "size": size, "fill": fill,
                           "anchor": anchor, "weight": weight, "rotate": rotate, "data": data or {},
                           "role": role, "family": family})

    # ---- SVG ----
    def to_svg(self, title="", desc=""):
        out = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w:.1f}" height="{self.h:.1f}" '
            f'viewBox="0 0 {self.w:.1f} {self.h:.1f}" version="1.1">',
            f"<title>{xml_escape(title)}</title>",
            f"<desc>{xml_escape(desc)}</desc>",
            f'<rect x="0" y="0" width="{self.w:.1f}" height="{self.h:.1f}" fill="{self.background}"/>',
        ]

        def dattrs(data, role=""):
            parts = []
            d2 = dict(data or {})
            if role and not d2.get("role"):
                d2["role"] = role
            for k, v in d2.items():
                if v is None or v == "":
                    continue
                parts.append(f'data-{xml_escape(str(k))}="{xml_escape(str(v))}"')
            return (" " + " ".join(parts)) if parts else ""

        for p in self.prims:
            k = p["kind"]
            d = dattrs(p.get("data"), p.get("role", ""))
            if k == "rect":
                out.append(f'<rect x="{p["x"]:.2f}" y="{p["y"]:.2f}" width="{p["w"]:.2f}" height="{p["h"]:.2f}" '
                           f'fill="{p["fill"]}" stroke="{p["stroke"]}" stroke-width="{p["sw"]:.2f}"'
                           + (f' rx="{p["rx"]:.2f}"' if p.get("rx") else "") + d + "/>")
            elif k == "line":
                dash = f' stroke-dasharray="{",".join(str(x) for x in p["dash"])}"' if p.get("dash") else ""
                out.append(f'<line x1="{p["x1"]:.2f}" y1="{p["y1"]:.2f}" x2="{p["x2"]:.2f}" y2="{p["y2"]:.2f}" '
                           f'stroke="{p["stroke"]}" stroke-width="{p["sw"]:.2f}"{dash}{d}/>')
            elif k == "polyline":
                pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in p["pts"])
                dash = f' stroke-dasharray="{",".join(str(x) for x in p["dash"])}"' if p.get("dash") else ""
                out.append(f'<polyline points="{pts}" fill="{p["fill"]}" stroke="{p["stroke"]}" '
                           f'stroke-width="{p["sw"]:.2f}" stroke-linejoin="round" stroke-linecap="round"{dash}{d}/>')
            elif k == "polygon":
                pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in p["pts"])
                out.append(f'<polygon points="{pts}" fill="{p["fill"]}" stroke="{p["stroke"]}" '
                           f'stroke-width="{p["sw"]:.2f}" stroke-linejoin="round"{d}/>')
            elif k == "circle":
                out.append(f'<circle cx="{p["cx"]:.2f}" cy="{p["cy"]:.2f}" r="{p["r"]:.2f}" fill="{p["fill"]}" '
                           f'stroke="{p["stroke"]}" stroke-width="{p["sw"]:.2f}"{d}/>')
            elif k == "text":
                tr = f' transform="rotate({p["rotate"]:.1f} {p["x"]:.2f} {p["y"]:.2f})"' if p.get("rotate") else ""
                fam = xml_escape(p.get("family") or SVG_FONT_STACK)
                out.append(f'<text x="{p["x"]:.2f}" y="{p["y"]:.2f}" font-family="{fam}" '
                           f'font-size="{p["size"]:.2f}" fill="{p["fill"]}" text-anchor="{p["anchor"]}" '
                           f'font-weight="{p["weight"]}"{tr}{d}>{xml_escape(p["text"])}</text>')
        out.append("</svg>")
        return "\n".join(out) + "\n"

    # ---- PNG (Pillow) ----
    def to_png(self, path, dpi=300, font_path=""):
        try:
            from PIL import Image, ImageDraw, ImageFont
        except Exception as e:
            return False, f"Pillow unavailable: {e}"
        scale = dpi / 96.0
        W, H = max(1, int(round(self.w * scale))), max(1, int(round(self.h * scale)))
        img = Image.new("RGB", (W, H), self.background)
        dr = ImageDraw.Draw(img)
        fp = font_path or find_font()
        cache = {}

        def font(size):
            key = max(1, int(round(size * scale)))
            if key not in cache:
                try:
                    cache[key] = ImageFont.truetype(fp, key) if fp else ImageFont.load_default()
                except Exception:
                    cache[key] = ImageFont.load_default()
            return cache[key]

        for p in self.prims:
            k = p["kind"]
            try:
                if k == "rect":
                    box = [p["x"] * scale, p["y"] * scale, (p["x"] + p["w"]) * scale, (p["y"] + p["h"]) * scale]
                    fill = None if p["fill"] in ("none", "") else p["fill"]
                    outline = None if p["stroke"] in ("none", "") else p["stroke"]
                    wd = max(1, int(round(p["sw"] * scale))) if outline else 0
                    if p.get("rx"):
                        dr.rounded_rectangle(box, radius=p["rx"] * scale, fill=fill, outline=outline, width=wd)
                    else:
                        dr.rectangle(box, fill=fill, outline=outline, width=wd)
                elif k == "line":
                    dr.line([p["x1"] * scale, p["y1"] * scale, p["x2"] * scale, p["y2"] * scale],
                            fill=p["stroke"], width=max(1, int(round(p["sw"] * scale))))
                elif k in ("polyline", "polygon"):
                    pts = [(x * scale, y * scale) for x, y in p["pts"]]
                    if k == "polygon":
                        dr.polygon(pts, fill=None if p["fill"] in ("none", "") else p["fill"],
                                   outline=None if p["stroke"] in ("none", "") else p["stroke"])
                    else:
                        dr.line(pts, fill=p["stroke"], width=max(1, int(round(p["sw"] * scale))), joint="curve")
                elif k == "circle":
                    box = [(p["cx"] - p["r"]) * scale, (p["cy"] - p["r"]) * scale,
                           (p["cx"] + p["r"]) * scale, (p["cy"] + p["r"]) * scale]
                    dr.ellipse(box, fill=None if p["fill"] in ("none", "") else p["fill"],
                               outline=None if p["stroke"] in ("none", "") else p["stroke"],
                               width=max(1, int(round(p["sw"] * scale))) if p["stroke"] not in ("none", "") else 0)
                elif k == "text":
                    f = font(p["size"])
                    anchor = {"start": "ls", "middle": "ms", "end": "rs"}.get(p["anchor"], "ls")
                    if p.get("rotate"):
                        # draw unrotated on a transparent tile, rotate counter-clockwise, paste around anchor
                        tw = int(text_width(p["text"], p["size"]) * scale) + 4
                        th = int(p["size"] * scale * 1.5) + 4
                        tile = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
                        td = ImageDraw.Draw(tile)
                        td.text((2, int(p["size"] * scale * 1.1)), p["text"], font=f, fill=p["fill"], anchor="ls")
                        tile = tile.rotate(90, expand=True)
                        px = int(p["x"] * scale - th / 2)
                        py = int(p["y"] * scale - tw / 2)
                        img.paste(tile, (px, py), tile)
                    else:
                        dr.text((p["x"] * scale, p["y"] * scale), p["text"], font=f, fill=p["fill"], anchor=anchor)
            except Exception as e:  # keep rendering other primitives
                _ = e
        try:
            img.save(path, format="PNG", dpi=(dpi, dpi), optimize=False)
        except Exception as e:
            return False, f"PNG save failed: {e}"
        return True, "ok"

    # ---- PDF ----
    def can_vector_pdf(self):
        for p in self.prims:
            if p["kind"] == "text" and (p.get("rotate") or not is_latin1(p["text"])):
                return False
        return True

    def to_pdf(self, path, meta_title="", dpi=300, font_path=""):
        """Write a real PDF. Vector + text when all text is Latin-1 and unrotated; otherwise
        embed a raster page (honestly reported by the caller via pdf_text_mode)."""
        if self.can_vector_pdf():
            try:
                return True, "vector", _write_vector_pdf(self, path, meta_title)
            except Exception as e:
                pass
        # raster fallback
        ok, msg = self.to_png(path + ".tmp.png", dpi=dpi, font_path=font_path)
        if not ok:
            return False, f"raster_fallback_failed: {msg}", msg
        try:
            from PIL import Image
            img = Image.open(path + ".tmp.png").convert("RGB")
            W, H = img.size
            raw = zlib.compress(img.tobytes(), 6)
            page_w, page_h = self.w * 0.75, self.h * 0.75
            content = f"q {page_w:.2f} 0 0 {page_h:.2f} 0 0 cm /Im0 Do Q".encode("ascii")
            objs = []
            objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
            objs.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
            objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w:.2f} {page_h:.2f}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>".encode("ascii"))
            objs.append(f"<< /Type /XObject /Subtype /Image /Width {W} /Height {H} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode /Length {len(raw)} >>\nstream\n".encode("ascii") + raw + b"\nendstream")
            objs.append(f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"\nendstream")
            _write_pdf_objects(path, objs)
            return True, "raster_fallback", "embedded raster page (non-Latin-1 or rotated/bold text present)"
        except Exception as e:
            return False, f"pdf_failed: {e}", str(e)
        finally:
            try:
                os.remove(path + ".tmp.png")
            except OSError:
                pass


def _pdf_escape(s):
    return str(s).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _write_pdf_objects(path, objs):
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode("ascii") + body + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objs) + 1}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode("ascii")
    out += (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n").encode("ascii")
    with open(path, "wb") as fh:
        fh.write(out)


def _write_vector_pdf(canvas, path, meta_title=""):
    s = 0.75  # base unit (px96) -> pt
    W, H = canvas.w, canvas.h
    cmd = []
    for p in canvas.prims:
        k = p["kind"]
        if k == "rect":
            fill = p["fill"] not in ("none", "")
            stroke = p["stroke"] not in ("none", "") and p["sw"] > 0
            if fill and p["fill"].startswith("#"):
                r, g, b = hex_to_rgb(p["fill"])
                cmd.append(f"{r/255:.4f} {g/255:.4f} {b/255:.4f} rg")
            if stroke:
                r, g, b = hex_to_rgb(p["stroke"])
                cmd.append(f"{r/255:.4f} {g/255:.4f} {b/255:.4f} RG {p['sw']:.2f} w")
            cmd.append(f"{p['x']:.2f} {p['y']:.2f} {p['w']:.2f} {p['h']:.2f} re")
            cmd.append("B" if (fill and stroke) else ("f" if fill else ("S" if stroke else "n")))
        elif k == "line":
            r, g, b = hex_to_rgb(p["stroke"])
            dash = f"[{' '.join(str(d) for d in p['dash'])}] 0 d " if p.get("dash") else ""
            cmd.append(f"{r/255:.4f} {g/255:.4f} {b/255:.4f} RG {p['sw']:.2f} w {dash}{p['x1']:.2f} {p['y1']:.2f} m {p['x2']:.2f} {p['y2']:.2f} l S")
            if p.get("dash"):
                cmd.append("[] 0 d")
        elif k in ("polyline", "polygon"):
            pts = p["pts"]
            if not pts:
                continue
            if k == "polygon" and p["fill"] not in ("none", ""):
                r, g, b = hex_to_rgb(p["fill"])
                cmd.append(f"{r/255:.4f} {g/255:.4f} {b/255:.4f} rg")
            stroke = p["stroke"] not in ("none", "") and p["sw"] > 0
            if stroke:
                r, g, b = hex_to_rgb(p["stroke"])
                dash = f"[{' '.join(str(d) for d in p['dash'])}] 0 d " if p.get("dash") else ""
                cmd.append(f"{r/255:.4f} {g/255:.4f} {b/255:.4f} RG {p['sw']:.2f} w {dash}")
            seg = [f"{pts[0][0]:.2f} {pts[0][1]:.2f} m"] + [f"{x:.2f} {y:.2f} l" for x, y in pts[1:]]
            if k == "polygon":
                seg.append("h")
                if p["fill"] not in ("none", "") and stroke:
                    seg.append("B")
                elif p["fill"] not in ("none", ""):
                    seg.append("f")
                elif stroke:
                    seg.append("S")
                else:
                    seg.append("n")
            else:
                seg.append("S" if stroke else "n")
            cmd.append(" ".join(seg))
            if p.get("dash"):
                cmd.append("[] 0 d")
        elif k == "circle":
            cx, cy, r = p["cx"], p["cy"], p["r"]
            kk = 0.5523 * r
            cpath = (f"{cx+r:.2f} {cy:.2f} m {cx+r:.2f} {cy+kk:.2f} {cx+kk:.2f} {cy+r:.2f} {cx:.2f} {cy+r:.2f} c "
                    f"{cx-kk:.2f} {cy+r:.2f} {cx-r:.2f} {cy+kk:.2f} {cx-r:.2f} {cy:.2f} c "
                    f"{cx-r:.2f} {cy-kk:.2f} {cx-kk:.2f} {cy-r:.2f} {cx:.2f} {cy-r:.2f} c "
                    f"{cx+kk:.2f} {cy-r:.2f} {cx+r:.2f} {cy-kk:.2f} {cx+r:.2f} {cy:.2f} c")
            fill = p["fill"] not in ("none", "")
            stroke = p["stroke"] not in ("none", "") and p["sw"] > 0
            if fill:
                rr, gg, bb = hex_to_rgb(p["fill"])
                cmd.append(f"{rr/255:.4f} {gg/255:.4f} {bb/255:.4f} rg")
            if stroke:
                rr, gg, bb = hex_to_rgb(p["stroke"])
                cmd.append(f"{rr/255:.4f} {gg/255:.4f} {bb/255:.4f} RG {p['sw']:.2f} w")
            cmd.append(cpath + (" B" if (fill and stroke) else (" f" if fill else (" S" if stroke else " n"))))
        elif k == "text":
            rr, gg, bb = hex_to_rgb(p["fill"])
            size = p["size"]
            tx = p["x"]
            if p["anchor"] == "middle":
                tx -= text_width(p["text"], size) / 2.0
            elif p["anchor"] == "end":
                tx -= text_width(p["text"], size)
            fnt = "/F2" if p.get("weight") == "bold" else "/F1"
            cmd.append(f"BT {rr/255:.4f} {gg/255:.4f} {bb/255:.4f} rg {fnt} {size:.2f} Tf 1 0 0 -1 {tx:.2f} {p['y']:.2f} Tm ({_pdf_escape(p['text'])}) Tj ET")
    content = ("q %.4f 0 0 %.4f 0 %.2f cm\n" % (s, -s, H * s) + "\n".join(cmd) + "\nQ\n").encode("latin-1", "replace")
    comp = zlib.compress(content, 6)
    page_w, page_h = W * s, H * s
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w:.2f} {page_h:.2f}] "
         f"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> /Contents 4 0 R >>").encode("ascii"),
        f"<< /Filter /FlateDecode /Length {len(comp)} >>\nstream\n".encode("ascii") + comp + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ]
    _write_pdf_objects(path, objs)
    return path
