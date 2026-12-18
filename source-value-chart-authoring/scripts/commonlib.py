"""Shared helpers: JSON/CSV IO, XLSX (+ minimal MAT) readers, formatting, provenance.

Standard library only. Every reader returns plain Python objects and a locator so
every number used later can be traced back to file / sheet / row / column.
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import sys
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path

SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".ipynb_checkpoints"}


# ----------------------------------------------------------------------------- io
def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        if default is not None:
            return default
        raise


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def rel(path, base):
    try:
        return str(Path(path).resolve().relative_to(Path(base).resolve()))
    except Exception:
        return str(path)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def slugify(s):
    s = re.sub(r"[^0-9A-Za-z._-]+", "-", str(s)).strip("-")
    return s[:80] or "item"


def walk_files(root, limit=4000):
    root = Path(root)
    out = []
    if not root.exists():
        return out
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            try:
                if p.is_symlink() or p.stat().st_size > 200 * 1024 * 1024:
                    continue
            except OSError:
                continue
            out.append(p)
            if len(out) >= limit:
                return out
    return out


# --------------------------------------------------------------------- formatting
def to_number(v):
    """Best-effort numeric coercion; returns None for blanks / non-numeric text."""
    if v is None:
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return None
        return float(v)
    s = str(v).strip()
    if not s or s.lower() in {"na", "n/a", "nan", "null", "none", "-", "--", "—"}:
        return None
    s2 = s.replace(",", "") if re.match(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$", s) else s
    s2 = s2.replace("%", "") if re.match(r"^-?\d+(\.\d+)?%$", s2) else s2
    try:
        v2 = float(s2)
    except ValueError:
        return None
    if math.isnan(v2) or math.isinf(v2):
        return None
    return v2


def fmt(v, sig=4):
    """Compact human-readable number, <=10 chars where possible."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, int):
        return str(v)
    if not isinstance(v, float) or math.isnan(v) or math.isinf(v):
        return str(v)
    if v == 0:
        return "0"
    av = abs(v)
    if av >= 100000 or av < 0.001:
        return f"{v:.3g}"
    digits = max(1, sig - 1 - int(math.floor(math.log10(av))))
    s = f"{v:.{min(digits, 8)}f}".rstrip("0").rstrip(".")
    return s or "0"


def pct(v, sig=3):
    return fmt(v * 100.0, sig) + "%"


def sha256_file(path):
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------- CSV
def read_csv_rows(path, delimiter=None, max_rows=200000):
    """Return (header, rows) from a delimited text file. Tolerates BOM and ragged rows."""
    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
        sample = fh.read(8192)
        fh.seek(0)
        if delimiter is None:
            counts = {d: sample.count(d) for d in [",", "\t", ";", "|"]}
            delimiter = max(counts, key=counts.get) if max(counts.values()) else ","
        reader = csv.reader(fh, delimiter=delimiter)
        rows = []
        header = None
        for i, row in enumerate(reader):
            if not row or all(c.strip() == "" for c in row):
                continue
            if header is None:
                header = [c.strip() for c in row]
                continue
            rows.append(row)
            if len(rows) >= max_rows:
                break
    if header is None:
        header = []
    width = len(header)
    norm = []
    for r in rows:
        if len(r) < width:
            r = r + [""] * (width - len(r))
        elif len(r) > width:
            r = r[:width]
        norm.append([c.strip() for c in r])
    return header, norm


# -------------------------------------------------------------------------- XLSX
_XL_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _xl_col_index(ref):
    m = re.match(r"([A-Z]+)(\d+)", ref or "")
    if not m:
        return None, None
    col = 0
    for ch in m.group(1):
        col = col * 26 + (ord(ch) - 64)
    return col - 1, int(m.group(2))


def read_xlsx(path, max_sheets=64, max_rows=100000):
    """Return [(sheet_name, header, rows)] using zipfile + ElementTree (no openpyxl)."""
    import xml.etree.ElementTree as ET

    sheets = []
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall(_XL_NS + "si"):
                parts = [t.text or "" for t in si.iter(_XL_NS + "t")]
                shared.append("".join(parts))
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = {}
        if "xl/_rels/workbook.xml.rels" in names:
            rr = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            for rel in rr:
                rels[rel.get("Id")] = rel.get("Target")
        for sh in wb.iter(_XL_NS + "sheet"):
            sname = sh.get("name") or "sheet"
            rid = sh.get(_REL_NS + "id") or sh.get("id")
            target = rels.get(rid, "")
            target = target.lstrip("/")
            if not target.startswith("xl/"):
                target = "xl/" + target
            if target not in names:
                # fallback: match by sheet name
                cand = [n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")]
                if not cand:
                    continue
                target = sorted(cand)[0]
            try:
                sroot = ET.fromstring(zf.read(target))
            except Exception:
                continue
            grid = []
            for row in sroot.iter(_XL_NS + "row"):
                cells = {}
                maxc = -1
                for c in row.findall(_XL_NS + "c"):
                    ref = c.get("r")
                    ci, _ri = _xl_col_index(ref)
                    t = c.get("t")
                    v = c.find(_XL_NS + "v")
                    is_el = c.find(_XL_NS + "is")
                    val = ""
                    if t == "s" and v is not None and v.text is not None:
                        idx = int(v.text)
                        val = shared[idx] if 0 <= idx < len(shared) else ""
                    elif t == "inlineStr" and is_el is not None:
                        val = "".join(x.text or "" for x in is_el.iter(_XL_NS + "t"))
                    elif v is not None:
                        val = v.text or ""
                    if t == "b":
                        val = "TRUE" if val == "1" else "FALSE"
                    if ci is None:
                        ci = maxc + 1
                    cells[ci] = val
                    maxc = max(maxc, ci)
                if cells:
                    grid.append((int(row.get("r") or len(grid) + 1), cells, maxc))
                if len(grid) >= max_rows:
                    break
            if not grid:
                sheets.append((sname, [], []))
                continue
            # locate header row: first row with >=2 non-empty text cells
            header_idx = 0
            for gi, (rnum, cells, maxc) in enumerate(grid[:10]):
                nonempty = [c for c in cells.values() if str(c).strip() != ""]
                if len(nonempty) >= 2 and sum(1 for c in nonempty if to_number(c) is None) >= 1:
                    header_idx = gi
                    break
            _r0, hcells, hmax = grid[header_idx]
            width = max(hmax, max(c[2] for c in grid[header_idx:])) + 1
            header = [str(hcells.get(j, "")).strip() for j in range(width)]
            if all(h == "" for h in header):
                header = [f"col{j+1}" for j in range(width)]
            rows = []
            for rnum, cells, maxc in grid[header_idx + 1:]:
                vals = [str(cells.get(j, "")).strip() for j in range(width)]
                if all(v == "" for v in vals):
                    continue
                rows.append({"__row__": rnum, "values": vals})
            sheets.append((sname, header, rows))
            if len(sheets) >= max_sheets:
                break
    return sheets


# --------------------------------------------------------------------------- MAT
_MI = {
    1: ("b", 1), 2: ("B", 1), 3: ("h", 2), 4: ("H", 2), 5: ("i", 4), 6: ("I", 4),
    7: ("f", 4), 9: ("d", 8), 12: ("q", 8), 13: ("Q", 8), 14: ("q", 8), 15: ("Q", 8),
    16: ("B", 1), 17: ("H", 2), 18: ("I", 4),
}


def read_mat_numeric(path, max_vars=500):
    """Read numeric 2-D matrices from a MATLAB v5 .mat file (stdlib only).

    Supports miMATRIX / miCOMPRESSED numeric real arrays, char arrays and empty
    arrays. Structs/cells/sparse are reported by name but skipped.
    Returns {var_name: {"shape": [r, c], "values": [[...]], "class": str}}.
    """
    import struct

    data = Path(path).read_bytes()
    if len(data) < 128:
        return {}
    out = {}

    def read_tag(buf, p):
        if p + 8 > len(buf):
            return None, None, p
        w0, w1 = struct.unpack("<II", buf[p:p + 8])
        if (w0 >> 16) != 0:  # small data element
            typ = w0 & 0xFFFF
            size = w0 >> 16
            return typ, buf[p + 4:p + 4 + size], p + 8
        if w0 not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18):
            return None, None, p
        size = w1
        payload = buf[p + 8:p + 8 + size]
        nxt = p + 8 + size + ((8 - (size % 8)) % 8)
        return w0, payload, nxt

    def parse_matrix(buf, pos):
        t, flags, p = read_tag(buf, pos)
        if t != 6 or flags is None or len(flags) < 8:
            return None
        flag0, flag1 = struct.unpack("<II", flags[:8])
        cls = flag1 & 0xFF
        tname, name, p = read_tag(buf, p)
        if tname != 1:
            return None
        vname = (name or b"").decode("utf-8", "replace")
        tdim, dims, p = read_tag(buf, p)
        if tdim != 5 or dims is None:
            out[vname] = {"shape": [], "values": [], "class": str(cls), "note": "non-numeric"}
            return None
        dl = list(struct.unpack("<" + "i" * (len(dims) // 4), dims[:(len(dims) // 4) * 4]))
        if len(dl) >= 2 and (dl[0] == 0 or dl[1] == 0):
            out[vname] = {"shape": dl[:2], "values": [], "class": "empty"}
            return None
        treal, real, p = read_tag(buf, p)
        if treal is None:
            return None
        if cls in (1, 10, 11, 12, 13):
            txt = (real or b"").decode("utf-16-le", "replace").rstrip("\x00")
            out[vname] = {"shape": dl[:2], "values": [txt], "class": "char"}
            return None
        code = _MI.get(treal)
        if code is None or real is None:
            out[vname] = {"shape": dl[:2], "values": [], "class": str(cls), "note": "unsupported element type"}
            return None
        fmtc, size = code
        n = len(real) // size
        vals = list(struct.unpack("<" + fmtc * n, real[: n * size]))
        rows = dl[0]
        cols = dl[1] if len(dl) > 1 else 1
        if cols == 0 or rows * cols != len(vals):
            mat = [vals]
        else:
            mat = [vals[i * cols:(i + 1) * cols] for i in range(rows)]
        out[vname] = {"shape": [rows, cols], "values": mat, "class": "numeric"}
        return None

    def walk(buf):
        p = 128
        while p + 8 <= len(buf):
            t, payload, nxt = read_tag(buf, p)
            if t is None:
                break
            if t == 15:  # miCOMPRESSED
                try:
                    sub = zlib.decompress(payload)
                except Exception:
                    p = nxt
                    continue
                if len(sub) >= 8 and struct.unpack("<I", sub[:4])[0] == 6:
                    parse_matrix(sub, 0)
                p = nxt
            elif t == 6:
                parse_matrix(buf, p)
                p = nxt
            else:
                p = nxt

    walk(data)
    return out


# -------------------------------------------------------------------------- text
def read_text_any(path, max_chars=200000):
    p = Path(path)
    suf = p.suffix.lower()
    if suf in {".txt", ".md", ".csv", ".tsv", ".json", ".jsonl", ".py", ".m", ".r", ".yaml", ".yml", ".tex", ".log", ".xml", ".html", ".htm"}:
        return p.read_text(encoding="utf-8", errors="replace")[:max_chars]
    return ""


def flatten_numbers(obj, prefix=""):
    """Yield (path, float) for every finite number inside a nested JSON object."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from flatten_numbers(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from flatten_numbers(v, f"{prefix}[{i}]")
    elif isinstance(obj, bool):
        return
    elif isinstance(obj, (int, float)):
        if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
            return
        yield prefix, float(obj)
    elif isinstance(obj, str):
        for m in re.finditer(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", obj):
            yield prefix, float(m.group(0))


def main_cli():  # pragma: no cover - helper for debugging
    if len(sys.argv) < 2:
        print("usage: commonlib.py <file>")
        return
    p = sys.argv[1]
    if p.endswith(".xlsx"):
        for name, header, rows in read_xlsx(p):
            print(name, len(rows), header[:8])
    elif p.endswith(".mat"):
        d = read_mat_numeric(p)
        for k, v in d.items():
            print(k, v.get("shape"), v.get("class"))
    else:
        print(read_text_any(p)[:2000])


if __name__ == "__main__":
    main_cli()
