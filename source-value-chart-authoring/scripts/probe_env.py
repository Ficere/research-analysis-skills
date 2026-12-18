#!/usr/bin/env python3
"""Report runtime facts for figure rendering: Python, Pillow, fonts, tools, input layout.

Read-only. Usage: python3 probe_env.py
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def main():
    mods = {m: bool(importlib.util.find_spec(m)) for m in ("PIL", "numpy", "matplotlib", "openpyxl", "cairosvg", "reportlab")}
    cli = {c: shutil.which(c) or "" for c in ("rsvg-convert", "inkscape", "soffice", "pdftoppm", "pdftotext", "tesseract", "fc-list", "unzip")}
    try:
        from figlib import FONT_CANDIDATES, find_font
        fonts = [p for p in FONT_CANDIDATES if Path(p).exists()]
        font = find_font()
    except Exception:
        fonts, font = [], ""
    files = []
    inp = Path("/input")
    if inp.exists():
        for p in sorted(inp.rglob("*")):
            if p.is_file():
                files.append(str(p.relative_to(inp)))
    out = {"python": sys.version.split()[0], "modules": mods, "cli": cli, "fonts_found": fonts[:6],
           "font_default": font, "input_files": files[:80], "input_file_count": len(files)}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    print("| Pillow:", "yes — PNG + raster-PDF fallback available" if mods["PIL"] else "NO — SVG/PDF only, PNG skipped honestly |")
    print("| font:", font or "(none found; Pillow default bitmap font)")


if __name__ == "__main__":
    main()
